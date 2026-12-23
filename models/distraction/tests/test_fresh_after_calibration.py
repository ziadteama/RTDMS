"""After calibration the eyes-shut seconds must not leave the driver flagged drowsy."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
_face_src = Path(__file__).resolve().parents[2] / "face" / "src"
if _face_src.is_dir() and str(_face_src) not in sys.path:
    sys.path.insert(0, str(_face_src))

pytest.importorskip("dms_face", reason="models/face not on path")

from drowsiness import Drowsiness  # noqa: E402, I001
from dms_face.blink import EyeState  # noqa: E402

DROWSY = SimpleNamespace(state=SimpleNamespace(value="drowsy"), reasons=["perclos"], perclos=0.4,
                         perclos_valid=True, blink_rate=None, closure_ms=3000)


class FakePipe:
    def __init__(self) -> None:
        self.eye = EyeState.CLOSED
        self.close = Mock()

    def process(self, frame, t):
        return SimpleNamespace(report=DROWSY, eye_state=self.eye, openness_smooth=None,
                               face_present=True, total_ms=1.0)


def make(calib_done: bool):
    d = Drowsiness.__new__(Drowsiness)
    d.given, d.calibrated, d.message, d.report = SimpleNamespace(frame=None), False, "", None
    d.reopen_deadline, d.profile_dir = None, "unused"
    d.pipe = FakePipe()
    d._new_pipeline = Mock(side_effect=FakePipe)
    d.calib = SimpleNamespace(update=Mock(return_value=([], calib_done)),
                              build=Mock(return_value=object()), step=None, left_s=None)
    return d


def test_quiet_until_eyes_open_then_fresh() -> None:
    d = make(calib_done=True)
    d.feed(10.0, None)  # calibration ends with the eyes still shut
    assert d.calibrated and d.reopen_deadline == pytest.approx(15.0)
    builds = d._new_pipeline.call_count
    assert d.feed(11.0, None)["state"] == "starting"  # still shut: nothing reported
    assert d._new_pipeline.call_count == builds
    d.pipe.eye = EyeState.OPEN
    assert d.feed(12.0, None)["state"] == "starting"  # eyes open: clean restart
    assert d._new_pipeline.call_count == builds + 1 and d.reopen_deadline is None
    assert d.feed(13.0, None)["state"] == "drowsy"  # reports flow again from the new pipeline


def test_grace_ends_even_if_eyes_never_seen_open() -> None:
    d = make(calib_done=True)
    d.feed(10.0, None)
    builds = d._new_pipeline.call_count
    d.feed(15.0, None)
    assert d._new_pipeline.call_count == builds + 1 and d.reopen_deadline is None


def test_failed_calibration_also_starts_fresh() -> None:
    d = make(calib_done=True)
    d.calib.build = Mock(side_effect=ValueError("eyes did not separate"))
    d.feed(10.0, None)
    assert d.message.startswith("calibration failed") and d.reopen_deadline is not None


def test_manual_reset_clears_report() -> None:
    d = make(calib_done=False)
    d.calib = None
    assert d.feed(1.0, None)["state"] == "drowsy"
    old = d.pipe
    d.reset()
    old.close.assert_called_once()
    assert d.report is None and d.pipe is not old
