"""Eating live: bites turn an information flag on; it never alerts and never blocks the camera."""

import sys
import threading
import types
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import held_live  # noqa: E402
import stream  # noqa: E402

from rtdms_distraction import eating_live  # noqa: E402
from rtdms_distraction.eating_live import EatingFlag, EatingLive  # noqa: E402

GRAY = np.zeros((480, 640), np.uint8)
MOUTH, FH = np.array([320.0, 240.0]), 100.0
DT = 0.2


def pose(at_mouth: bool) -> np.ndarray:
    kp = np.zeros((17, 3))
    kp[9] = (*(MOUTH if at_mouth else (20, 470)), 0.9)
    return kp


class Inline:
    """Executor that answers at once, so a verdict is collected on the next feed."""

    def __init__(self, **_):
        pass

    def submit(self, fn, *args):
        f = Future()
        try:
            f.set_result(fn(*args))
        except Exception as e:  # noqa: BLE001
            f.set_exception(e)
        return f

    def shutdown(self, **_):
        pass


@pytest.fixture
def inline(monkeypatch):
    monkeypatch.setattr(eating_live, "ThreadPoolExecutor", Inline)
    monkeypatch.setattr(stream, "ThreadPoolExecutor", Inline)


class Judge:
    threshold = 0.5

    def __init__(self, p=0.9):
        self.p, self.calls = p, []

    def __call__(self, x, pictures):
        assert x.shape == (20, 18) and x.dtype == np.float32 and len(pictures) == 20
        self.calls.append(pictures)
        if isinstance(self.p, Exception):
            raise self.p
        return self.p


class Run:
    """Feeds a live check on a 0.2 s clock."""

    def __init__(self, judge, mouth=MOUTH, fh=FH):
        self.live, self.t, self.mouth, self.fh = EatingLive(judge), 0.0, mouth, fh
        self.out = []

    def play(self, seconds, at_mouth=False, veto=False):
        for _ in range(round(seconds / DT)):
            self.t += DT
            self.out.append(self.live.feed(self.t, GRAY, None, pose(at_mouth), self.mouth,
                                           self.fh, veto))
        return self.live.state

    def bite(self, **kw):
        self.play(0.6, at_mouth=True, **kw)
        return self.play(1.2, **kw)


# --- EatingFlag ---------------------------------------------------------------

def test_flag_holds_from_the_latest_bite_and_expires():
    f = EatingFlag()
    f.verdict(0.0, 0.49, 0.5, visit=0)
    assert not f.on(0.0)
    f.verdict(10.0, 0.5, 0.5, visit=9)
    assert f.on(10.0) and f.on(29.9) and not f.on(30.1)
    f.verdict(25.0, 0.9, 0.5, visit=24)
    assert f.on(44.9) and not f.on(45.1)


def test_meal_needs_two_hand_visits_within_a_minute():
    f = EatingFlag()
    for at in (1.0, 2.5, 4.0, 5.5):  # one hand that stays at the mouth
        f.verdict(at, 0.9, 0.5, visit=0)
    f.verdict(6.5, 0.9, 0.5, visit=6)  # the pose lost it for a moment
    assert f.on(7) and not f.meal(7)
    f.verdict(12.0, 0.9, 0.5, visit=11)
    assert f.meal(12) and f.meal(60.9) and not f.meal(61.1)
    f = EatingFlag()
    f.verdict(0.0, 0.9, 0.5, visit=0)
    f.verdict(61.0, 0.9, 0.5, visit=60)
    assert not f.meal(61)


def test_long_hand_visit_is_not_a_meal(inline):
    e = EatingLive(Judge())
    for k in range(60):  # 8 s at the mouth, then away
        s = e.feed(k * DT, GRAY, None, pose(k < 40), MOUTH, FH, False)
        assert not s["meal"]
    assert s["on"] and len(e.judge.calls) >= 4


# --- EatingLive ---------------------------------------------------------------

def test_bite_turns_on_once_then_expires(inline):
    r = Run(Judge())
    s = r.bite()
    assert s["on"] and not s["meal"] and s["p"] == 0.9 and s["judge_ms"] is not None
    assert [o["onset"] for o in r.out].count(True) == 1
    assert any(p is not None and p.shape == (128, 128) for p in r.live.judge.calls[0])
    r.play(3)
    assert r.bite()["meal"]
    assert [o["onset"] for o in r.out].count(True) == 1  # extended, not a new onset
    r.play(18)
    assert r.live.state["on"]
    assert not r.play(3)["on"]


def test_below_threshold_stays_off(inline):
    r = Run(Judge(0.4))
    s = r.bite()
    assert not s["on"] and s["p"] == 0.4


def test_missing_mouth_is_never_judged(inline):
    r = Run(Judge(), mouth=None, fh=None)
    assert not r.bite()["on"] and not r.live.judge.calls
    assert all(row[2] is None for row in r.live.tracker.rows)


def test_veto_at_due_time_and_turns_the_flag_off(inline):
    r = Run(Judge())
    assert not r.bite(veto=True)["on"]
    assert not r.live.judge.calls and r.live.tracker.rows
    r.play(3)
    assert r.bite()["on"]
    s = r.play(DT, veto=True)
    assert not s["on"] and not s["meal"] and s["p"] is None
    assert not r.play(1)["on"]


def test_veto_keeps_the_earlier_bites(inline):
    r = Run(Judge())
    r.bite()
    r.play(6)
    s = r.play(3, veto=True)  # a sip between two bites
    assert s["on"] and s["p"] is None
    assert not r.play(12)["on"]  # still ends 20 s after the bite


def test_veto_when_the_verdict_finishes(inline):
    r = Run(Judge())
    r.play(0.6, at_mouth=True)
    while r.live.job is None:
        r.play(DT)
    assert not r.play(DT, veto=True)["on"]
    assert not r.play(1)["on"] and r.live.job is None


def test_nan_is_no_guess_and_judging_goes_on(inline):
    r = Run(Judge())
    r.bite()
    r.live.judge.p = float("nan")
    r.play(3)
    s = r.bite()
    assert not s["on"] and s["p"] is None and r.live.error is None
    r.live.judge.p = 0.9
    r.play(3)
    assert r.bite()["on"]


def test_exception_stops_judging(inline, capsys):
    r = Run(Judge())
    r.bite()
    r.live.judge.p = RuntimeError("bad net")
    r.play(3)
    s = r.bite()
    assert not s["on"] and s["p"] is None and "bad net" in r.live.error
    r.live.judge.p = 0.9
    r.play(3)
    assert not r.bite()["on"] and len(r.live.judge.calls) == 2
    assert capsys.readouterr().err.count("eating stopped") == 1


@pytest.mark.parametrize("jump", [-30.0, 6.0])
def test_time_jump_starts_over(inline, jump):
    r = Run(Judge())
    r.bite()
    r.t += jump
    s = r.play(DT)
    assert not s["on"] and not s["meal"] and s["p"] is None and len(r.live.tracker.rows) == 1


class Blocked(Judge):
    def __init__(self):
        super().__init__()
        self.go = threading.Event()

    def __call__(self, x, pictures):
        self.go.wait(5)
        return super().__call__(x, pictures)


def test_slow_judge_does_not_block_and_the_next_due_is_dropped():
    r = Run(Blocked())
    r.bite()  # returns although the judge is still waiting
    first = r.live.job[0]
    assert not first.done() and not r.live.state["on"] and r.live.dropped == 0
    due = r.live.job[1]
    r.play(3)
    r.bite()
    assert r.live.dropped == 1 and r.live.job[0] is first
    r.live.judge.go.set()
    first.result(5)
    s = r.play(DT)
    assert s["on"] and r.live.flag.last == due  # applied with the due time
    r.live.close()


def test_time_jump_forgets_a_running_verdict():
    r = Run(Blocked())
    r.bite()
    first = r.live.job[0]
    r.t += 10
    r.play(DT)
    r.live.judge.go.set()
    first.result(5)
    s = r.play(DT)
    assert not s["on"] and s["p"] is None and r.live.job is None
    r.live.close()


# --- stream.py ------------------------------------------------------------------

class Held:
    """A drinking check that sees a hand come to the mouth, leave, and nothing to drink."""

    def __init__(self, *_):
        self.kp, self.mouth, self.fh, self.last_pose = None, None, None, -1e9

    def feed(self, t, *_):
        self.last_pose, self.mouth, self.fh = t, MOUTH, FH
        self.kp = pose(1 < t < 1.7)
        return dict(eating_drinking=False, kind=None, near=False, object=None, seen=None,
                    ms=0.0, onsets=[])


def run_stream(monkeypatch, load_judge, argv):
    fake = types.ModuleType("rtdms_distraction.eating_model")
    fake.load_judge = load_judge
    monkeypatch.setitem(sys.modules, "rtdms_distraction.eating_model", fake)
    monkeypatch.setattr(held_live, "HeldLive", Held)
    source = Mock(size=(640, 480))
    source.read.side_effect = [(GRAY, i * DT) for i in range(20)] + [(None, None)]
    res = SimpleNamespace(face=None, view=GRAY, baseline={"progress": 1}, behaviours={},
                          timings_ms={}, level="none")
    pipe = Mock()
    pipe.roi = SimpleNamespace(out_w=640, out_h=480, rectified=False, rect=None)
    pipe.process.return_value = res
    log = Mock()
    log.update.return_value = []
    monkeypatch.setattr(stream, "open_source", lambda *a, **kw: source)
    monkeypatch.setattr(stream, "DistractionPipeline", lambda *a, **kw: pipe)
    monkeypatch.setattr(stream, "EventLog", lambda *a, **kw: log)
    shared = stream.Shared()
    stream.pipeline_loop(stream.parse_args(argv), shared)
    return shared.status, res


@pytest.mark.parametrize("extra", [[], ["--no-detect"]])
def test_stream_reports_eating_but_never_alerts(inline, monkeypatch, capsys, extra):
    status, res = run_stream(monkeypatch, lambda folder: Judge(),
                             ["--held", "--eating", *extra])
    assert status["eating"] == {"on": True, "meal": False, "p": 0.9, "near": False}
    assert "eating" in status["ms"] and res.level == "none"
    out = capsys.readouterr().out
    assert out.count("eating (info only)") == 1 and "ALERT" not in out


def test_stream_goes_on_without_the_eating_model(monkeypatch, capsys):
    def missing(folder):
        raise FileNotFoundError("no eating model")

    status, _ = run_stream(monkeypatch, missing, ["--held", "--eating"])
    assert "eating" not in status and "held" in status
    assert "[stream] eating disabled: no eating model" in capsys.readouterr().err


def test_flag_is_off_by_default_and_needs_held():
    assert not stream.parse_args([]).eating
    assert stream.parse_args(["--held", "--eating"]).eating_models == "models/eating_v1"
    with pytest.raises(SystemExit):
        stream.parse_args(["--eating"])
