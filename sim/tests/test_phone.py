import json
import shutil
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from rtdms_sim import phone
from rtdms_sim.phone import PLUG_IN, DemoPhone, PhoneScreen, pick_device


def test_pick_device_says_what_to_do() -> None:
    head = "List of devices attached\n"
    assert pick_device(head + "\n") == (None, PLUG_IN)
    assert pick_device(head + "abc\tunauthorized\n") == (None, "Allow USB debugging on the phone")
    assert pick_device(head + "abc\toffline\n") == (None, PLUG_IN)
    assert pick_device(head + "x\toffline\nabc\tdevice\n")[0] == "abc"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_last_picture_of_a_still_screen_arrives_and_end_of_stream_returns() -> None:
    """A phone-shaped H.264 stream over TCP: red, then blue, then the screen stays still with the
    connection open. The blue picture must be shown, not held back in a decoder."""
    video = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=464x1024:r=30:d=0.5",
         "-f", "lavfi", "-i", "color=blue:s=464x1024:r=30:d=0.5", "-filter_complex", "concat",
         "-c:v", "libx264", "-tune", "zerolatency", "-f", "h264", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    server = socket.create_server(("127.0.0.1", 0))
    done = threading.Event()

    def phone() -> None:
        conn, _ = server.accept()
        with conn:
            conn.sendall(video)
            done.wait(10)

    threading.Thread(target=phone, daemon=True).start()
    screen = PhoneScreen((90, 200))
    reader = threading.Thread(
        target=screen.decode, args=(f"tcp://127.0.0.1:{server.getsockname()[1]}",)
    )
    reader.start()
    middle = (100 * 90 + 45) * 3
    end = time.monotonic() + 8
    colour = (0, 0, 0)
    while time.monotonic() < end and not (colour[2] > 200 and colour[0] < 50):
        frame = screen.latest()
        if frame is not None:
            assert len(frame[1]) == 90 * 200 * 3
            colour = tuple(frame[1][middle : middle + 3])
        time.sleep(0.02)
    done.set()
    reader.join(timeout=5)
    server.close()
    assert colour[2] > 200 and colour[0] < 50
    assert not reader.is_alive()


PAGE = """<!doctype html><body style="margin:0;background:#0000ff"><script>
const paint = (c) => { document.body.style.background = c; };
let clicked = false, speed = null;
navigator.geolocation.watchPosition((p) => { speed = p.coords.speed; });
document.onmouseup = () => { clicked = true; };
setInterval(async () => {
  const outside = await fetch('http://example.com/', { mode: 'no-cors' })
    .then(() => true, () => false);
  const alert = await (await fetch('/alert')).json();
  const missing = (await fetch('/physio')).status === 404;
  const seeded = JSON.parse(localStorage.getItem('sahi.settings')).state.callTarget === 'off'
    && JSON.parse(localStorage.getItem('sahi.contacts')).every((c) => c.name.startsWith('Demo'));
  if (outside || !missing || !seeded) paint('#ffff00');
  else if (clicked && Math.round(speed) === 20) paint('#00ff00');
  else paint(alert.pattern === 'max' ? '#ff0000' : '#0000ff');
}, 100);
</script>"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_demo_phone_follows_the_alert_takes_clicks_and_reaches_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "index.html").write_text(PAGE)
    monkeypatch.setattr(phone, "WEB_APP", tmp_path)
    alert = {"pattern": "max"}

    class Pi(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(alert).encode())

        def log_message(self, format: str, *args: object) -> None:
            pass

    pi = ThreadingHTTPServer(("127.0.0.1", 0), Pi)
    threading.Thread(target=pi.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{pi.server_port}/alert"
    screen = DemoPhone((90, 200), url, url)

    def wait_for(rgb: tuple[int, int, int]) -> None:
        end, got = time.monotonic() + 15, None
        while time.monotonic() < end:
            frame = screen.latest()
            got = tuple(frame[1][:3]) if frame else None
            if got and all(abs(a - b) < 40 for a, b in zip(got, rgb, strict=True)):
                return
            time.sleep(0.02)
        raise AssertionError(f"wanted {rgb}, the screen shows {got} ({screen.status})")

    screen.start()
    try:
        wait_for((255, 0, 0))
        alert["pattern"] = "none"
        wait_for((0, 0, 255))
        screen.gps(30.0, 31.2, 72.0)
        screen.click(0.5, 0.5, True)
        screen.click(0.5, 0.5, False)
        wait_for((0, 255, 0))
    finally:
        screen.close()
        pi.shutdown()
