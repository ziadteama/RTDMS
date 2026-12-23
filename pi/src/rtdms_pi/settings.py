"""Thread-safe, persistent settings; callers validate merged candidates."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from threading import RLock
from typing import Any


class SettingsStore:
    def __init__(self, path: Path | str | None = None) -> None:
        self.lock = RLock()
        self._paused_generation: int | None = None
        self.owner_session: Callable[[], tuple[int, float, float]] | None = None
        self.path = Path(path) if path is not None else None
        self._data: dict[str, Any] = {
            "profile": "default",
            "profiles": ["default", "driver-2"],
            "sensitivity": "normal",
            "eye_closure_s": 2.0,
            "offroad_gaze_s": 2.0,
            "phone_s": 1.0,
            "detectors": dict.fromkeys(("drowsiness", "distraction", "phone", "physiology"), True),
        }
        if self.path is not None and self.path.is_file():
            self._load()

    def _load(self) -> None:
        assert self.path is not None
        try:
            content = self.path.read_text(encoding="utf-8")
            data = json.loads(content)
            if isinstance(data, dict):
                data.pop("paused", None)
                self._data = self.merged(data)
        except Exception:
            pass

    def read(self) -> dict[str, Any]:
        with self.lock:
            self.expire_pause()
            return {**deepcopy(self._data), "paused": self._paused_generation is not None}

    def expire_pause(self) -> None:
        with self.lock:
            if self._paused_generation is not None and self.owner_session is not None:
                generation, end, now = self.owner_session()
                if self._paused_generation != generation or now - end >= 600:
                    self._paused_generation = None

    def merged(self, subset: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            candidate = deepcopy(self._data)
            candidate.update(deepcopy(subset))
            if isinstance(subset.get("detectors"), dict):
                candidate["detectors"] = (
                    deepcopy(self._data.get("detectors", {})) | subset["detectors"]
                )
            if "category_sensitivity" in subset:
                categories = subset["category_sensitivity"]
                if not isinstance(categories, dict) or any(
                    k not in {"drowsiness", "distraction", "phone", "drinking"}
                    or v not in ("low", "normal", "high")
                    for k, v in categories.items()
                ):
                    raise ValueError("invalid category sensitivity")
                candidate["category_sensitivity"] = (
                    self._data.get("category_sensitivity", {}) | categories
                )
            return candidate

    def update(self, validated: dict[str, Any]) -> None:
        with self.lock:
            candidate = self.merged(validated)
            paused = candidate.pop("paused", None)
            if candidate != self._data and self.path is not None:
                self._save(candidate)
            self._data = candidate
            if paused is not None and self.owner_session is not None:
                self._paused_generation = self.owner_session()[0] if paused is True else None

    def _save(self, data: dict[str, Any]) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with open(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        except BaseException:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            raise
