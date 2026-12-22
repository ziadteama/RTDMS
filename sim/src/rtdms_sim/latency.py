"""Link latency: how long after fusion changes its decision does the sim see it?

Runs the fake Pi (real fusion code) as an HTTP server in real time on this machine, flips the
virtual driver between states, and times when the sim's bridge (10 Hz polling, real HTTP)
reports the new decision. Both ends share this machine's monotonic clock, so the numbers are
exact. This is the sim <-> Pi link's share of the latency budget; the camera and fusion on the
Pi add their own, measured on the hardware (see sim/README.md, "Measuring on the hardware").

  python -m rtdms_sim.latency --trials 40
"""

from __future__ import annotations

import argparse
import statistics
import threading
import time

from .bridge import PiBridge, pi_urls
from .fake_pi import FakePi, serve


def measure(trials: int, period_s: float, runtime_port: int, camera_port: int) -> list[float]:
    fake = FakePi([])
    servers = serve(fake, "127.0.0.1", runtime_port, camera_port, hz=50.0)
    alert_url, camera_url = pi_urls("127.0.0.1", runtime_port, camera_port)
    bridge = PiBridge(alert_url, camera_url, period_s=period_s)
    bridge.start()
    delays: list[float] = []
    try:
        time.sleep(0.5)
        for i in range(trials):
            calling = i % 2 == 0  # phone call on/off flips fusion between none and continuous
            want = "continuous" if calling else "none"
            fake.set_driver({"call": calling})
            # when fusion itself changed (fake Pi runs it at 50 Hz): first snapshot showing it
            changed_at = None
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                if changed_at is None and fake.snapshot()[0]["pattern"] == want:
                    changed_at = time.monotonic()
                if changed_at is not None and bridge.state().pattern == want:
                    delays.append(time.monotonic() - changed_at)
                    break
                time.sleep(0.001)
            time.sleep(3.5)  # past the alert policy's 3 s hold and cooldowns before the next flip
    finally:
        bridge.stop()
        for s in servers:
            threading.Thread(target=s.shutdown, daemon=True).start()
    return delays


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--trials", type=int, default=20)
    p.add_argument("--period-s", type=float, default=0.1, help="bridge poll period")
    p.add_argument("--runtime-port", type=int, default=18090)
    p.add_argument("--camera-port", type=int, default=18080)
    a = p.parse_args(argv)
    d = sorted(x * 1000 for x in measure(a.trials, a.period_s, a.runtime_port, a.camera_port))
    if not d:
        print("no samples")
        return
    p95 = d[min(len(d) - 1, int(round(0.95 * (len(d) - 1))))]
    print(
        f"fusion decision -> sim sees it, {len(d)} trials, poll every {a.period_s * 1000:.0f} ms:"
    )
    print(
        f"  median {statistics.median(d):.0f} ms, p95 {p95:.0f} ms, max {d[-1]:.0f} ms, "
        f"min {d[0]:.0f} ms"
    )


if __name__ == "__main__":
    main()
