from rtdms_sim.pullover import MovePhase, RightLaneMover


def run(m: RightLaneMover, steps: list[tuple[float, int, bool]]) -> list[tuple[MovePhase, int]]:
    out = []
    for t, lanes, clear in steps:
        c = m.update(t, lanes, clear)
        out.append((c.phase, c.lane_shift))
    return out


def test_signals_then_moves_one_lane_at_a_time_to_the_rightmost() -> None:
    m = RightLaneMover()
    m.start(0.0)
    assert m.update(0.0, 2, True).phase is MovePhase.SIGNAL
    c = m.update(1.0, 2, True)
    assert c.phase is MovePhase.SIGNAL and c.lane_shift == 0 and c.right_blinker
    c = m.update(2.1, 2, True)
    assert c.phase is MovePhase.CHANGE and c.lane_shift == 1 and c.lanes_to_go == 2
    assert m.update(3.0, 2, True).lane_shift == 1  # still crossing
    c = m.update(4.0, 1, True)  # arrived in the middle lane: settle before the next change
    assert c.lane_shift == 0
    assert m.update(5.0, 1, True).lane_shift == 0
    assert m.update(6.1, 1, True).lane_shift == 1
    m.update(7.0, 0, True)
    c = m.update(7.5, 0, True)
    assert c.phase is MovePhase.CHANGE and c.right_blinker  # rightmost must hold 1 s
    c = m.update(8.1, 0, True)
    assert c.phase is MovePhase.DONE and not c.right_blinker and c.lane_shift == 0


def test_waits_for_a_gap() -> None:
    m = RightLaneMover()
    m.start(0.0)
    m.update(0.0, 1, False)
    c = m.update(3.0, 1, False)
    assert c.phase is MovePhase.WAIT and c.lane_shift == 0 and c.right_blinker
    assert m.update(3.5, 1, True).lane_shift == 1


def test_already_rightmost_is_done_at_once_and_stays_done() -> None:
    m = RightLaneMover()
    m.start(0.0)
    c = m.update(0.0, 0, False)
    assert c.phase is MovePhase.DONE and not c.right_blinker
    assert m.update(5.0, 1, True).phase is MovePhase.DONE  # an on-ramp is not a lane to take
    m.start(10.0)  # a new alert starts over
    assert m.update(10.0, 1, True).phase is MovePhase.SIGNAL
