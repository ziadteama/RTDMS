from dms_fusion import AlertPattern, decide
from dms_fusion.emergency import EmergencyInputs as In
from dms_fusion.emergency import EmergencyMonitor, EmergencyStage

CLOSED = 9000.0  # ms, past the 8 s trigger


def run(m: EmergencyMonitor, steps: list[tuple[float, In]]) -> list[EmergencyStage]:
    return [m.update(t, x).stage for t, x in steps]


def test_short_closure_stays_normal():
    m = EmergencyMonitor()
    assert run(m, [(0, In(closure_ms=3000)), (5, In(closure_ms=7900))]) == [
        EmergencyStage.NORMAL, EmergencyStage.NORMAL]


def test_watch_worn_still_wrist_fires_after_10s():
    m = EmergencyMonitor()
    still = In(closure_ms=CLOSED, worn=True, wrist_still_s=60)
    stages = run(m, [(0, still), (9.9, still), (10.0, still)])
    assert stages == [EmergencyStage.WAITING, EmergencyStage.WAITING, EmergencyStage.EMERGENCY]


def test_no_watch_waits_20s():
    m = EmergencyMonitor()
    x = In(closure_ms=CLOSED)
    assert run(m, [(0, x), (19, x), (20, x)])[-2:] == [
        EmergencyStage.WAITING, EmergencyStage.EMERGENCY]


def test_abnormal_hr_at_good_quality_shortens_wait():
    m = EmergencyMonitor()
    x = In(closure_ms=CLOSED, worn=True, wrist_still_s=60, hr_bpm=35, hr_quality="good")
    assert run(m, [(0, x), (5, x)]) == [EmergencyStage.WAITING, EmergencyStage.EMERGENCY]


def test_abnormal_hr_at_bad_quality_is_ignored():
    m = EmergencyMonitor()
    x = In(closure_ms=CLOSED, worn=True, wrist_still_s=60, hr_bpm=35, hr_quality="bad")
    assert run(m, [(0, x), (5, x)]) == [EmergencyStage.WAITING, EmergencyStage.WAITING]


def test_missing_hr_never_blocks():
    m = EmergencyMonitor()
    x = In(closure_ms=CLOSED, worn=True, wrist_still_s=60, hr_bpm=None, hr_quality=None)
    assert run(m, [(0, x), (10, x)])[-1] is EmergencyStage.EMERGENCY


def test_ack_clears_waiting():
    m = EmergencyMonitor()
    start = In(closure_ms=CLOSED, worn=True, wrist_still_s=60)
    assert run(m, [(0, start), (4, In(closure_ms=CLOSED, ack=True))]) == [
        EmergencyStage.WAITING, EmergencyStage.NORMAL]


def test_brief_eye_open_does_not_clear_waiting():
    m = EmergencyMonitor()
    assert m.update(0, In(closure_ms=CLOSED)).stage is EmergencyStage.WAITING
    assert m.update(0.5, In(closure_ms=0)).stage is EmergencyStage.WAITING
    assert m.update(1.0, In(closure_ms=CLOSED)).stage is EmergencyStage.WAITING


def test_sustained_eye_open_clears_waiting():
    m = EmergencyMonitor()
    assert m.update(0, In(closure_ms=CLOSED)).stage is EmergencyStage.WAITING
    assert m.update(1.0, In(closure_ms=0)).stage is EmergencyStage.WAITING
    assert m.update(2.6, In(closure_ms=0)).stage is EmergencyStage.NORMAL


def test_wrist_move_does_not_clear_waiting():
    m = EmergencyMonitor()
    m.update(0, In(closure_ms=CLOSED, worn=True, wrist_still_s=60))
    assert m.update(3, In(closure_ms=12_000, worn=True, wrist_still_s=0.2)).stage is (
        EmergencyStage.WAITING)
    assert m.update(10, In(closure_ms=20_000, worn=True, wrist_still_s=0.1)).stage is (
        EmergencyStage.EMERGENCY)


def test_face_lost_is_not_a_response():
    m = EmergencyMonitor()
    assert run(m, [(0, In(closure_ms=CLOSED)), (20, In(closure_ms=None))])[-1] is (
        EmergencyStage.EMERGENCY)


def test_ack_before_trigger_keeps_normal():
    m = EmergencyMonitor()
    assert m.update(0, In(closure_ms=CLOSED, ack=True)).stage is EmergencyStage.NORMAL


def test_decide_maps_stages():
    m = EmergencyMonitor()
    waiting = m.update(0, In(closure_ms=CLOSED))
    d = decide(face={"state": "drowsy"}, emergency=waiting)
    assert d.pattern is AlertPattern.MAX and d.emergency is None
    assert d.reasons[0] == "driver not responding"
    fired = m.update(20, In(closure_ms=CLOSED))
    d = decide(face={"state": "drowsy"}, emergency=fired)
    assert d.pattern is AlertPattern.MAX and d.emergency == "unresponsive"


def test_ack_restarts_the_count_instead_of_flapping():
    m = EmergencyMonitor()
    worn = {"worn": True, "wrist_still_s": 60}
    assert m.update(0, In(closure_ms=CLOSED, **worn)).stage is EmergencyStage.WAITING
    assert m.update(2, In(closure_ms=11000, ack=True, **worn)).stage is EmergencyStage.NORMAL
    # eyes still shut, ACK no longer fresh: no re-escalation until 8 s after the response
    stages = [m.update(t, In(closure_ms=11000 + (t - 2) * 1000, **worn)).stage
              for t in (2.3, 3, 6, 9.9)]
    assert all(s is EmergencyStage.NORMAL for s in stages)
    assert m.update(10, In(closure_ms=19000, **worn)).stage is EmergencyStage.WAITING


def test_sustained_eyes_opening_clears_the_restart_rule():
    m = EmergencyMonitor()
    m.update(0, In(closure_ms=CLOSED))
    m.update(1, In(closure_ms=0))
    m.update(2.6, In(closure_ms=0))  # sustained open: full reset of restart latch
    assert m.update(3, In(closure_ms=CLOSED)).stage is EmergencyStage.WAITING


LOST = In(closure_ms=None, eyes_lost=True)  # camera works, eyes cannot be seen


def closing(m: EmergencyMonitor, until_s: float, start: float = 0.0) -> None:
    """Eyes shut from `start`, seen at 10 Hz up to and including `until_s`."""
    for i in range(round((until_s - start) * 10) + 1):
        t = start + i / 10
        m.update(t, In(closure_ms=(t - start) * 1000))


def test_eyes_lost_during_a_closure_keep_the_count():
    m = EmergencyMonitor()
    closing(m, 3.0)
    assert run(m, [(3.1, LOST), (7.9, LOST), (8.0, LOST)]) == [
        EmergencyStage.NORMAL, EmergencyStage.NORMAL, EmergencyStage.WAITING]
    assert run(m, [(27.9, LOST), (28.0, LOST)]) == [
        EmergencyStage.WAITING, EmergencyStage.EMERGENCY]


def test_eyes_lost_after_a_blink_or_with_open_eyes_raise_nothing():
    for closed_s in (0.0, 1.4):
        m = EmergencyMonitor()
        closing(m, closed_s)
        assert set(run(m, [(t, LOST) for t in range(2, 60)])) == {EmergencyStage.NORMAL}


def test_a_failed_camera_ends_the_carried_count():
    m = EmergencyMonitor()
    closing(m, 3.0)
    m.update(3.1, LOST)
    m.update(3.2, In(closure_ms=None))  # camera failure: nothing is known any more
    assert set(run(m, [(t, LOST) for t in range(4, 60)])) == {EmergencyStage.NORMAL}


def test_open_eyes_end_the_carried_count():
    m = EmergencyMonitor()
    closing(m, 3.0)
    run(m, [(3.1, LOST), (5.0, In(closure_ms=0)), (5.4, In(closure_ms=0))])
    assert set(run(m, [(t, LOST) for t in range(6, 60)])) == {EmergencyStage.NORMAL}


def test_count_continues_when_the_eyes_come_back_still_shut():
    m = EmergencyMonitor()
    closing(m, 3.0)
    # The blink detector restarts after a loss: 0 for a moment, then a fresh short closure.
    stages = run(m, [(3.1, LOST), (4.0, In(closure_ms=0)), (4.1, In(closure_ms=100)),
                     (7.9, In(closure_ms=3900)), (8.0, In(closure_ms=4000))])
    assert stages[-2:] == [EmergencyStage.NORMAL, EmergencyStage.WAITING]


def test_ack_ends_the_carried_count_for_good():
    m = EmergencyMonitor()
    closing(m, 3.0)
    ack = In(closure_ms=None, eyes_lost=True, ack=True)
    assert run(m, [(8.0, LOST), (9.0, ack)]) == [EmergencyStage.WAITING, EmergencyStage.NORMAL]
    assert set(run(m, [(t, LOST) for t in range(10, 60)])) == {EmergencyStage.NORMAL}


def test_unseen_eyes_do_not_clear_waiting():
    m = EmergencyMonitor()
    assert run(m, [(0, In(closure_ms=CLOSED)), (1, LOST), (5, LOST)])[-1] is EmergencyStage.WAITING


def test_reset_forgets_a_carried_count():
    m = EmergencyMonitor()
    closing(m, 3.0)
    m.update(3.1, LOST)
    m.reset()
    assert set(run(m, [(t, LOST) for t in range(4, 60)])) == {EmergencyStage.NORMAL}
