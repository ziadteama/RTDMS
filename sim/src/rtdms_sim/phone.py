"""The driver's phone (the Sahi app) inside the sim window: a real one over USB, or simulated.

`PhoneScreen`: scrcpy's own server runs on the phone and sends the screen as raw H.264; ffmpeg
decodes it into frames of the panel's size. Needs `adb`, `scrcpy` and `ffmpeg` on PATH and USB
debugging allowed on the phone. View only: nothing is installed on the phone, clicked, recorded or
saved.

`DemoPhone`: no phone needed. The app's web build runs in a hidden Chrome (`phone_demo.mjs`) and
reads the same /alert and /status as the car. It can be clicked. Needs `node`, and Chrome or Edge.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import threading
from pathlib import Path

import pygame

SERVER_ON_PHONE = "/data/local/tmp/scrcpy-server-rtdms.jar"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEMO_JS = Path(__file__).with_name("phone_demo.mjs")
WEB_APP = Path(__file__).resolve().parents[2] / "phone_app"
PLUG_IN = "Plug in the phone and turn on USB debugging"


def pick_device(adb_devices: str) -> tuple[str | None, str]:
    """(serial, what to tell the user) from the output of `adb devices`."""
    rows = [ln.split() for ln in adb_devices.splitlines()[1:] if len(ln.split()) >= 2]
    for serial, state, *_ in rows:
        if state == "device":
            return serial, "Connecting to the phone"
    if any(state == "unauthorized" for _, state, *_ in rows):
        return None, "Allow USB debugging on the phone"
    return None, PLUG_IN


class PhoneScreen:
    """Keeps the newest frame of the phone's screen; reconnects forever; never blocks the caller."""

    def __init__(self, size: tuple[int, int]) -> None:
        self.size = size
        self.status = PLUG_IN
        self._frame: tuple[int, bytes] | None = None  # (sequence number, RGB)
        self._stop = threading.Event()
        self._procs: list[subprocess.Popen[bytes]] = []
        self._thread = threading.Thread(target=self._loop, daemon=True, name="phone-screen")

    def start(self) -> None:
        self._thread.start()

    def latest(self) -> tuple[int, bytes] | None:
        """(sequence number, RGB of `size`), or None while there is no picture (see `status`)."""
        return self._frame

    def click(self, x: float, y: float, down: bool) -> None:
        """A mouse button at (x, y), 0..1 of the screen. Nothing on a real phone: view only."""

    def gps(self, lat: float, lon: float, kmh: float) -> None:
        """Where the car is and how fast it goes. Nothing on a real phone: it has its own GPS."""

    def close(self) -> None:
        self._stop.set()
        for _ in range(20):  # again, in case the thread was just starting one of them
            self._kill()
            if not self._thread.is_alive():
                break
            self._thread.join(timeout=0.25)

    def _kill(self) -> None:
        for p in self._procs:
            p.kill()
        self._procs = []

    def _loop(self) -> None:
        tools = {name: shutil.which(name) for name in ("adb", "scrcpy", "ffmpeg")}
        missing = [name for name, path in tools.items() if path is None]
        if missing:
            self.status = f"Not installed: {', '.join(missing)}"
            return
        self._adb = str(tools["adb"])
        server = Path(str(tools["scrcpy"])).with_name("scrcpy-server")
        while not self._stop.is_set():
            try:
                serial, self.status = pick_device(self._run("devices"))
                if serial is not None:
                    self._stream(serial, server, str(tools["scrcpy"]))
            except (OSError, subprocess.SubprocessError) as e:
                self.status = "The phone did not answer"
                if not self._stop.is_set():
                    print(f"phone screen: {e}")
            self._frame = None
            self._kill()
            self._stop.wait(2.0)

    def _run(self, *args: str) -> str:
        r = subprocess.run(
            [self._adb, *args],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
            creationflags=NO_WINDOW,
        )
        return r.stdout

    def _stream(self, serial: str, server: Path, scrcpy: str) -> None:
        version = subprocess.run(
            [scrcpy, "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=NO_WINDOW,
        ).stdout.split()[1]  # the server only accepts its own version
        self._run("-s", serial, "push", str(server), SERVER_ON_PHONE)
        port = int(self._run("-s", serial, "forward", "tcp:0", "localabstract:scrcpy"))
        try:
            on_phone = subprocess.Popen(
                [
                    self._adb,
                    "-s",
                    serial,
                    "shell",
                    f"CLASSPATH={SERVER_ON_PHONE} app_process / com.genymobile.scrcpy.Server"
                    f" {version} tunnel_forward=true raw_stream=true audio=false control=false"
                    f" cleanup=false max_size={max(1024, self.size[1])} max_fps=30",
                ],
                stdin=subprocess.DEVNULL,  # else adb takes the keys typed in this terminal
                creationflags=NO_WINDOW,
            )
            self._procs.append(on_phone)
            # the server needs a moment: until then adb accepts the connection and drops it
            while not self._stop.is_set() and on_phone.poll() is None:
                self.decode(f"tcp://127.0.0.1:{port}")
                self._stop.wait(0.3)
        finally:
            self._run("-s", serial, "forward", "--remove", f"tcp:{port}")

    def decode(self, url: str) -> None:
        """Reads frames from a raw H.264 stream until it ends."""
        w, h = self.size
        fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=area,pad={w}:{h}:-1:-1"
        ffmpeg = subprocess.Popen(
            # one thread and a tiny probe: pictures come out one frame late, the first one at once.
            # Not `-fflags nobuffer`: it drops the first key frame, so nothing is ever shown.
            [
                "ffmpeg",
                "-v",
                "quiet",
                "-nostdin",
                "-flags",
                "low_delay",
                "-threads",
                "1",
                "-probesize",
                "32",
                "-analyzeduration",
                "1",
                "-f",
                "h264",
                "-i",
                url,
                "-an",
                "-vf",
                fit,
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ],
            stdout=subprocess.PIPE,
            creationflags=NO_WINDOW,
        )
        self._procs.append(ffmpeg)
        assert ffmpeg.stdout is not None
        seq = self._frame[0] if self._frame else 0
        while len(rgb := ffmpeg.stdout.read(w * h * 3)) == w * h * 3:
            seq += 1
            self._frame = (seq, rgb)
        ffmpeg.kill()
        ffmpeg.wait()
        if ffmpeg in self._procs:  # not already cleared by close()
            self._procs.remove(ffmpeg)


class DemoPhone(PhoneScreen):
    """The app without a phone: its web build in a hidden browser, following the sim's alerts."""

    def __init__(self, size: tuple[int, int], alert_url: str, camera_url: str) -> None:
        super().__init__(size)
        self.status = "Starting the app"
        self._urls = (alert_url, camera_url)

    def click(self, x: float, y: float, down: bool) -> None:
        self._tell(f"{'down' if down else 'up'} {x:.4f} {y:.4f}")

    def gps(self, lat: float, lon: float, kmh: float) -> None:
        self._tell(f"gps {lat:.6f} {lon:.6f} {kmh:.1f}")

    def _tell(self, line: str) -> None:
        try:
            for p in list(self._procs):
                assert p.stdin is not None
                p.stdin.write(f"{line}\n".encode())
                p.stdin.flush()
        except (OSError, ValueError):
            pass  # it is restarting

    def _kill(self) -> None:
        for p in self._procs:
            assert p.stdin is not None
            try:
                p.stdin.close()  # lets it close its browser and delete the temporary profile
                p.wait(timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()
        self._procs = []

    def _loop(self) -> None:
        node = shutil.which("node")
        if node is None:
            self.status = "Not installed: node"
            return
        if not (WEB_APP / "index.html").is_file():
            self.status = "Build the app first: start.ps1 -PhoneDemo"
            return
        while not self._stop.is_set():
            w, h = self.size
            # it closes its browser when our end of stdin goes away, also if the sim is killed
            p = subprocess.Popen(
                [node, str(DEMO_JS), str(WEB_APP), *self._urls, str(w), str(h)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                creationflags=NO_WINDOW,
            )
            self._procs.append(p)
            assert p.stdout is not None
            seq = 0
            while len(head := p.stdout.read(4)) == 4:
                png = p.stdout.read(int.from_bytes(head, "big"))
                try:
                    picture = pygame.image.load(io.BytesIO(png), "phone.png")
                except pygame.error:
                    continue
                if picture.get_size() != self.size:
                    picture = pygame.transform.smoothscale(picture, self.size)
                seq += 1
                self._frame = (seq, pygame.image.tobytes(picture, "RGB"))
            self._frame = None
            self._kill()
            self._stop.wait(2.0)
