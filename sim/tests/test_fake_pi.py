"""The fake Pi runs the real fusion code, so these timings are the Pi's timings."""

from rtdms_sim.fake_pi import SCENARIOS, FakePi


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def run(pi: FakePi, clock: Clock, until_s: float, dt: float = 0.1) -> list[tuple[float, str, bool]]:
    """Step at 10 Hz; return (time, pattern, emergency) at every change."""
    out: list[tuple[float, str, bool]] = []
    start = clock.t
    for i in range(round(until_s / dt) + 1):
        clock.t = start + round(i * dt, 6)
        pi.step()
        a = pi.snapshot()[0]
        item = (a["pattern"], bool(a.get("emergency")))
        if not out or out[-1][1:] != item:
            out.append((round(clock.t, 1), *item))
    return out


def first(changes: list[tuple[float, str, bool]], pattern: str, emergency: bool = False) -> float:
    return next(t for t, p, e in changes if p == pattern and e == emergency)


def test_unresponsive_without_watch_waits_20_s() -> None:
    clock = Clock()
    changes = run(FakePi(SCENARIOS["unresponsive"], clock=clock), clock, 45)
    assert first(changes, "max") == 18.0  # eyes shut at 10 s + 8 s closure trigger
    assert first(changes, "max", True) == 38.0  # + 20 s no-watch window


def test_watch_worn_shortens_the_wait_to_10_s() -> None:
    clock = Clock()
    changes = run(FakePi(SCENARIOS["unresponsive_watch"], clock=clock), clock, 35)
    assert first(changes, "max", True) == 28.0


def test_slumping_out_of_view_after_waiting_still_ends_in_emergency() -> None:
    clock = Clock()
    changes = run(FakePi(SCENARIOS["slump"], clock=clock), clock, 45)
    assert any(e for _, _, e in changes)


def test_slumping_out_of_view_before_the_trigger_escalates_on_time() -> None:
    clock = Clock()
    pi = FakePi([(1.0, {"eyes_closed": True}), (5.0, {"face": False})], clock=clock)
    changes = run(pi, clock, 40)
    assert first(changes, "max") == 9.0  # eyes shut at 1 s + 8 s, though the face left at 5 s
    assert first(changes, "max", True) == 29.0


def test_leaving_the_view_with_open_eyes_raises_nothing() -> None:
    clock = Clock()
    changes = run(FakePi([(5.0, {"face": False})], clock=clock), clock, 40)
    assert {p for _, p, _ in changes} == {"none"}


def test_opening_the_eyes_cancels_waiting() -> None:
    clock = Clock()
    changes = run(FakePi(SCENARIOS["recover"], clock=clock), clock, 40)
    assert first(changes, "max") == 18.0
    assert not any(e for _, _, e in changes)
    assert changes[-1][1] == "none"


def test_phone_call_is_continuous() -> None:
    clock = Clock()
    changes = run(FakePi(SCENARIOS["phone"], clock=clock), clock, 20)
    assert first(changes, "continuous") == 10.0


def test_manual_driver_changes_and_ack() -> None:
    clock = Clock()
    pi = FakePi(clock=clock)
    pi.set_driver({"eyes_closed": True, "unknown_key": 1})
    changes = run(pi, clock, 12)
    assert first(changes, "max") == 8.0
    pi.set_driver({"ack": True})
    pi.step()
    assert pi.snapshot()[0]["pattern"] != "max" or pi.snapshot()[0].get("emergency") is None


def test_camera_payload_reports_closure() -> None:
    clock = Clock()
    pi = FakePi([(0.0, {"eyes_closed": True})], clock=clock)
    run(pi, clock, 3)
    cam = pi.snapshot()[1]
    assert cam["face"] is True and cam["drowsiness"]["closure_ms"] >= 3000
