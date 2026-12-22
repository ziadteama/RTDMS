"""Board health on disk every 10 s, so a reboot or a slow drive leaves evidence.

One CSV line per sample, forced to the card: after a power cut the last line shows the
temperature, supply voltage and throttle flags seconds before it. Board figures only, nothing
about the driver.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

FIELDS = ("uptime_s", "temp_c", "volts_5v", "throttled", "cpu_pct", "mem_used_mb", "fps", "camera")
MAX_BYTES = 5_000_000  # about a month of driving; one older file is kept


class HealthLog:
    def __init__(
        self,
        path: Path,
        probe: Callable[[], Mapping[str, Any]],
        period_s: float = 10.0,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.path, self.probe, self.period_s, self.wall = path, probe, period_s, wall
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def write(self) -> None:
        d = self.probe()
        if self.path.exists() and self.path.stat().st_size > MAX_BYTES:
            self.path.replace(self.path.with_suffix(".old.csv"))
        new = not self.path.exists()
        row = [f"{self.wall():.0f}", *("" if d.get(k) is None else str(d[k]) for k in FIELDS)]
        with self.path.open("a", encoding="utf-8") as f:
            if new:
                f.write(",".join(("t", *FIELDS)) + "\n")
            f.write(",".join(row) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _run(self) -> None:
        failed = False
        while not self._stop.wait(self.period_s):
            try:
                self.write()
                failed = False
            except Exception:  # a full card must not touch the driver's alerts
                if not failed:
                    logging.getLogger(__name__).exception("health log write failed")
                failed = True

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="health-log")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
