"""Wi-Fi hotspot pairing and QR generation for the RTDMS Pi runtime."""

from __future__ import annotations

import argparse
import base64
import fcntl
import hmac
import io
import os
import secrets
import socket
import sys
import tempfile
from pathlib import Path
from typing import Any

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_private(path: Path, content: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write((content + "\n").encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
            os.replace(tmp, path)
            sync_directory(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def normalize(code: str) -> str:
    if not code.isascii():
        raise ValueError("invalid setup code")
    code = code.replace("-", "").upper()
    if len(code) != 16 or not set(code) <= set(ALPHABET):
        raise ValueError("invalid setup code")
    return code


def derive_psk(code: str) -> str:
    digest = hmac.digest(normalize(code).encode("ascii"), b"Sahi-WiFi-v1", "sha256")
    return base64.urlsafe_b64encode(digest)[:24].decode("ascii")


def provision(state: Path, psk_file: Path | None = None, rotate: bool = False) -> str:
    """Serialize first boot against the label CLI. Never promote a legacy token."""
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = state / "setup_code"
    with (state / ".provision").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if rotate or not path.exists():
            atomic_private(path, "".join(secrets.choice(ALPHABET) for _ in range(16)))
        path.chmod(0o600)
        code = normalize(path.read_text().strip())
        target = psk_file or state / "wifi_psk"
        if not target.exists() or target.read_bytes() != (derive_psk(code) + "\n").encode():
            atomic_private(target, derive_psk(code))
        target.chmod(0o600)
        (state / "token").unlink(missing_ok=True)
        return code


def build_pairing(
    ssid: str,
    psk: str,
    url: str,
    ble: str,
    token: str,
    contract: int = 1,
) -> dict[str, Any]:
    """Build pairing dictionary matching contracts/pi-link/schemas/qr.schema.json."""
    return {
        "ssid": ssid,
        "psk": psk,
        "url": url,
        "ble": ble,
        "token": token,
        "contract": contract,
    }


def _escape_wifi_value(val: str) -> str:
    r"""Standard Wi-Fi QR escaping of \ ; , : " in values."""
    val = val.replace("\\", "\\\\")
    for ch in (";", ",", ":", '"'):
        val = val.replace(ch, f"\\{ch}")
    return val


def _escape_url_value(val: str) -> str:
    r"""Escape backslash and semicolon in URL field to preserve field delimiters."""
    val = val.replace("\\", "\\\\")
    val = val.replace(";", "\\;")
    return val


def wifi_qr_string(p: dict[str, Any]) -> str:
    """Generate Wi-Fi QR pairing string matching contract specification."""
    ssid = _escape_wifi_value(str(p["ssid"]))
    psk = _escape_wifi_value(str(p["psk"]))
    url = _escape_url_value(str(p["url"]))
    ble = _escape_wifi_value(str(p["ble"]))
    token = _escape_wifi_value(str(p["token"]))
    contract = int(p["contract"])
    return f"WIFI:T:WPA;S:{ssid};P:{psk};U:{url};B:{ble};K:{token};V:{contract};;"


def render_qr_ascii(text: str) -> str:
    """Render QR code as ASCII art string.

    Requires qrcode library (lazy import).
    Raises RuntimeError("install rtdms-pi[qr]") if not installed.
    """
    try:
        import qrcode
    except ImportError as exc:
        raise RuntimeError("install rtdms-pi[qr]") from exc

    qr: Any = qrcode.QRCode()  # qrcode ships no type hints
    qr.add_data(text)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for rtdms-pair."""
    parser = argparse.ArgumentParser(
        prog="rtdms-pair",
        description="Print Wi-Fi hotspot pairing QR string and ASCII QR code.",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path(
            os.getenv(
                "STATE_DIRECTORY",
                str(Path.home() / ".local/state/rtdms")
                if (Path.home() / ".local/state/rtdms/pair.sock").exists()
                else "/var/lib/rtdms",
            )
        ),
        help="Directory storing pairing state and tokens (default: /var/lib/rtdms)",
    )
    parser.add_argument(
        "--ssid",
        default=os.getenv("RTDMS_SSID", "RTDMS-Pi"),
        help="Wi-Fi SSID (default: RTDMS-Pi)",
    )
    parser.add_argument(
        "--psk-file",
        type=Path,
        default=os.getenv("RTDMS_PSK_FILE"),
        help="Path to file containing Wi-Fi PSK (default: STATE_DIRECTORY/wifi_psk)",
    )
    parser.add_argument(
        "--url",
        default=os.getenv("RTDMS_URL", "http://10.42.0.1:8080"),
        help="HTTP base URL (default: http://10.42.0.1:8080)",
    )
    parser.add_argument(
        "--ble",
        default=os.getenv("RTDMS_BLE_NAME", "RTDMS-Pi"),
        help="BLE device name (default: RTDMS-Pi)",
    )
    parser.add_argument(
        "--rotate-token",
        action="store_true",
        help="Rotate setup code offline. Existing ownership is preserved.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force printing PSK/token even if stdout is not a TTY",
    )

    parser.add_argument("--open-window", action="store_true")
    args = parser.parse_args(argv)
    if args.open_window:
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(3)
                client.connect(str(args.state_dir / "pair.sock"))
                client.sendall(b"open")
                if client.recv(2) == b"ok":
                    return 0
        except OSError:
            pass
        sys.stderr.write("Cannot open window. Check runtime, state directory and ownership.\n")
        return 1

    if not sys.stdout.isatty() and not args.force:
        sys.stderr.write("Error: stdout is not a TTY. Use --force to print secrets.\n")
        return 1

    token = provision(args.state_dir, args.psk_file, args.rotate_token)
    psk = derive_psk(token)
    pairing = build_pairing(
        ssid=args.ssid,
        psk=psk,
        url=args.url,
        ble=args.ble,
        token=token,
    )

    qr_str = wifi_qr_string(pairing)
    print(qr_str)
    print("-".join(token[i : i + 4] for i in range(0, 16, 4)))

    try:
        ascii_qr = render_qr_ascii(qr_str)
        sys.stdout.write(ascii_qr)
    except RuntimeError:
        pass

    return 0


if __name__ == "__main__":
    sys.exit(main())
