import math

import pytest

from rtdms_sim.pullover import (
    Phase,
    PulloverInputs,
    PulloverPlanner,
    pure_pursuit_steer,
    ramp,
    speed_command,
)


def inputs(v: float, lanes: int, clear: bool = True, err: float = 0.0) -> PulloverInputs:
    return PulloverInputs(
        speed_mps=v,
        lanes_to_right=lanes,
        right_lane_clear=clear,
        lane_width_m=3.5,
        lateral_error_m=err,
    )


def test_ramp() -> None:
    assert ramp(10, 0, 2) == 8
    assert ramp(10, 20, 2) == 12
    assert ramp(10, 10.5, 2) == 10.5


def test_full_pullover_from_the_left_lane() -> None:
    p = PulloverPlanner()
    v, lanes, t, dt = 27.0, 2, 0.0, 0.1
    p.start(t, v)
    seen: list[Phase] = []
    shifts = 0
    while t < 120:
        c = p.update(t, inputs(v, lanes))
        if not seen or seen[-1] is not c.phase:
            seen.append(c.phase)
        if c.lane_shift:
            shifts += 1
            if shifts % 20 == 0:  # the car arrives in the next lane after a while
                lanes -= 1
        v = c.target_speed_mps  # perfect speed tracking
        if c.done:
            break
        t = round(t + dt, 6)
    assert seen == [Phase.SIGNAL, Phase.CHANGE_LANE, Phase.EDGE, Phase.BRAKE, Phase.DONE]
    assert lanes == 0 and c.done and c.target_speed_mps == 0.0


def test_signals_for_2_s_before_moving() -> None:
    p = PulloverPlanner()
    p.start(0.0, 20.0)
    assert p.update(1.9, inputs(20, 2)).lane_shift == 0
    c = p.update(2.0, inputs(20, 2))
    assert c.phase is Phase.CHANGE_LANE and c.lane_shift == 1 and c.right_blinker


def test_waits_for_a_clear_right_lane() -> None:
    p = PulloverPlanner()
    p.start(0.0, 20.0)
    c = p.update(2.5, inputs(20, 1, clear=False))
    assert c.phase is Phase.CHANGE_LANE and c.lane_shift == 0
    assert p.update(3.0, inputs(20, 1, clear=True)).lane_shift == 1


def test_already_in_rightmost_lane_goes_to_edge_once_confirmed() -> None:
    p = PulloverPlanner()
    p.start(0.0, 15.0)
    t = 1.9
    while t < 2.95:
        c = p.update(t, inputs(15, 0))
        assert c.phase is not Phase.EDGE
        t = round(t + 0.05, 6)
    c = p.update(3.05, inputs(15, 0))
    assert c.phase is Phase.EDGE and c.lane_shift == 0


def test_a_brief_zero_lane_reading_does_not_end_lane_changes() -> None:
    p = PulloverPlanner()
    p.start(0.0, 20.0)
    p.update(2.0, inputs(20, 2))  # first change starts
    p.update(3.0, inputs(20, 1))  # arrived
    p.update(3.5, inputs(20, 0))  # junction glitch: reads 0 for half a second
    c = p.update(4.0, inputs(20, 1))
    assert c.phase is Phase.CHANGE_LANE
    c = p.update(5.1, inputs(20, 1))
    assert c.lane_shift == 1  # keeps going right


def test_settles_between_lane_changes() -> None:
    p = PulloverPlanner()
    p.start(0.0, 20.0)
    p.update(2.0, inputs(20, 2))  # commit to the first change
    assert p.update(3.0, inputs(20, 1)).lane_shift == 0  # arrived: settle
    assert p.update(4.0, inputs(20, 1)).lane_shift == 0
    assert p.update(5.1, inputs(20, 1)).lane_shift == 1  # settle_s (2 s) passed


def test_edge_offset_stays_inside_the_lane() -> None:
    p = PulloverPlanner()
    p.start(0.0, 10.0)
    t = 0.0
    while t < 20:
        c = p.update(t, inputs(10, 0))
        t += 0.1
    assert c.edge_offset_m == pytest.approx(3.5 / 2 - 1.0 - 0.3)


def test_stop_decelerates_at_about_2_mps2() -> None:
    p = PulloverPlanner()
    p.start(0.0, 11.0)
    t, prev, v = 0.0, None, 11.0
    rates = []
    while t < 30:
        c = p.update(t, inputs(v, 0))
        v = c.target_speed_mps  # perfect speed tracking
        if c.phase is Phase.BRAKE and prev is not None and c.target_speed_mps > 0:
            rates.append((prev - c.target_speed_mps) / 0.1)
        prev = c.target_speed_mps
        if c.done:
            break
        t = round(t + 0.1, 6)
    assert c.done and max(rates) == pytest.approx(2.0, rel=1e-3)


def test_blocked_right_lane_slows_down_to_let_traffic_pass() -> None:
    p = PulloverPlanner()
    p.start(0.0, 15.0)
    t, c = 0.0, None
    while t < 12.0:
        c = p.update(t, inputs(c.target_speed_mps if c else 15.0, 2, clear=False))
        t = round(t + 0.1, 6)
    assert c is not None and c.phase is Phase.CHANGE_LANE and c.lane_shift == 0
    assert c.target_speed_mps == pytest.approx(25 / 3.6, abs=0.05)
    c = p.update(t, inputs(c.target_speed_mps, 2, clear=True))
    assert c.lane_shift == 1  # the gap opened


def test_gives_up_and_stops_in_lane_when_never_clear() -> None:
    p = PulloverPlanner()
    p.start(0.0, 15.0)
    t, c = 0.0, None
    while t < 40.0:
        c = p.update(t, inputs(c.target_speed_mps if c else 15.0, 2, clear=False))
        t = round(t + 0.1, 6)
        if c.done:
            break
    assert c is not None and c.done and c.lane_shift == 0 and p.gave_up


def test_already_stopped_car_stays_in_place() -> None:
    p = PulloverPlanner()
    p.start(0.0, 0.5)
    c = p.update(0.1, inputs(0.4, 2))
    assert c.lane_shift == 0 and c.phase is Phase.BRAKE and c.target_speed_mps < 0.5
    c = p.update(0.5, inputs(0.0, 2))
    assert c.done and c.lane_shift == 0


def test_pure_pursuit_sign_and_limits() -> None:
    assert pure_pursuit_steer(10, 0, 2.9, math.radians(70)) == 0.0
    assert pure_pursuit_steer(10, 1, 2.9, math.radians(70)) > 0  # target to the right: steer right
    assert pure_pursuit_steer(10, -1, 2.9, math.radians(70)) < 0
    assert pure_pursuit_steer(0.1, 5, 2.9, math.radians(10)) == 1.0  # clamped


def test_stanley_sign_and_approach_limit() -> None:
    from rtdms_sim.pullover import stanley_steer

    mx = math.radians(70)
    assert stanley_steer(0.0, 0.0, 20, mx) == 0.0
    assert stanley_steer(0.0, -1.0, 20, mx) > 0  # car left of the path: steer right
    assert stanley_steer(math.radians(5), 0.0, 20, mx) < 0  # pointing right: steer left
    # a lane-width gap is closed no faster than the lateral limit (1.2 m/s at 20 m/s ≈ 3.4°)
    big = stanley_steer(0.0, -3.5, 20, mx)
    assert big == pytest.approx(math.asin(1.2 / 20) / mx, rel=1e-6)


def test_speed_command() -> None:
    assert speed_command(0.2, 0.0) == (0.0, 1.0)  # hold the stop
    thr, brk = speed_command(10, 20)
    assert thr > 0 and brk == 0
    thr, brk = speed_command(20, 10)
    assert thr == 0 and brk > 0
