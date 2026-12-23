import pytest

from rtdms_sim.controller import (
    Gearbox,
    InputConfig,
    InputShaper,
    RawInput,
    deadzone,
    expo_curve,
    key_steer_limit,
    steer_lock,
)

CFG = InputConfig()
NO_FILTER = InputConfig(steer_time_constant_s=0.0)


def test_deadzone_kills_stick_drift_and_still_reaches_full_scale() -> None:
    assert deadzone(0.05, 0.08) == 0.0
    assert deadzone(-0.08, 0.08) == 0.0
    assert deadzone(1.0, 0.08) == 1.0
    assert deadzone(-1.0, 0.08) == -1.0
    assert 0.0 < deadzone(0.2, 0.08) < 0.2  # rescaled, continuous past the edge


def test_expo_keeps_ends_and_softens_centre() -> None:
    assert expo_curve(1.0, 0.6) == pytest.approx(1.0)
    assert expo_curve(-1.0, 0.6) == pytest.approx(-1.0)
    assert abs(expo_curve(0.3, 0.6)) < 0.3


def test_steer_lock_falls_with_speed() -> None:
    assert steer_lock(0.0, CFG) == 1.0
    assert steer_lock(CFG.full_lock_kmh, CFG) == 1.0
    assert steer_lock(CFG.high_speed_kmh, CFG) == pytest.approx(CFG.high_speed_lock)
    assert steer_lock(300.0, CFG) == pytest.approx(CFG.high_speed_lock)
    mid = steer_lock((CFG.full_lock_kmh + CFG.high_speed_kmh) / 2, CFG)
    assert CFG.high_speed_lock < mid < 1.0


def test_full_stick_at_highway_speed_is_limited() -> None:
    out = InputShaper(NO_FILTER).update(RawInput(steer=1.0), speed_kmh=110.0, dt=1 / 30)
    assert out.steer == pytest.approx(CFG.high_speed_lock)


def test_filter_ramps_instead_of_jumping() -> None:
    shaper = InputShaper(CFG)
    first = shaper.update(RawInput(steer=1.0), speed_kmh=0.0, dt=1 / 30).steer
    assert 0.0 < first < 0.5
    for _ in range(60):  # 2 s
        last = shaper.update(RawInput(steer=1.0), speed_kmh=0.0, dt=1 / 30).steer
    assert last == pytest.approx(1.0, abs=1e-3)


def test_a_steering_key_is_gentle_at_speed_and_builds_up() -> None:
    def hold(speed: float, ticks: int, shaper: InputShaper) -> float:
        for _ in range(ticks):
            steer = shaper.update(RawInput(steer=1.0, keys=True), speed, 1 / 30).steer
        return steer

    shaper = InputShaper(CFG)
    tap = hold(100.0, 2, shaper)  # 0.07 s
    full = hold(100.0, 60, shaper)
    assert 0 < tap < full / 2
    assert full == pytest.approx(key_steer_limit(100.0, CFG)) and full < 0.1
    for _ in range(7):  # let go: straight again in 0.2 s
        steer = shaper.update(RawInput(keys=True), 100.0, 1 / 30).steer
    assert steer == pytest.approx(0.0, abs=1e-9)
    assert hold(5.0, 60, InputShaper(CFG)) == pytest.approx(CFG.key_lock)  # parking still turns


def test_reset_recentres_steering() -> None:
    shaper = InputShaper(CFG)
    for _ in range(30):
        shaper.update(RawInput(steer=-1.0), speed_kmh=0.0, dt=1 / 30)
    shaper.reset()
    assert shaper.update(RawInput(), speed_kmh=0.0, dt=1 / 30).steer == 0.0


def test_triggers_and_out_of_range_input_are_clamped() -> None:
    out = InputShaper(NO_FILTER).update(
        RawInput(steer=5.0, throttle=1.7, brake=-0.3), speed_kmh=0.0, dt=1 / 30
    )
    assert out.steer == 1.0
    assert out.throttle == 1.0
    assert out.brake == 0.0


def test_stick_for_inverts_the_shaping() -> None:
    from rtdms_sim.controller import stick_for

    for speed in (0.0, 60.0, 110.0):
        for want in (-0.3, -0.05, 0.02, 0.2):
            stick = stick_for(want, speed, CFG)
            out = InputShaper(NO_FILTER).update(RawInput(steer=stick), speed, 1 / 30)
            assert out.steer == pytest.approx(want, abs=1e-3)
    assert stick_for(0.9, 110.0, CFG) == pytest.approx(1.0)  # beyond the lock: full stick


def test_resting_triggers_read_zero() -> None:
    out = InputShaper(NO_FILTER).update(
        RawInput(throttle=0.02, brake=0.03), speed_kmh=50.0, dt=1 / 30
    )
    assert out.throttle == 0.0 and out.brake == 0.0


def test_reverse_button_works_stopped_and_is_refused_while_moving() -> None:
    g = Gearbox()
    assert not g.toggle(30.0)
    assert not g.reverse
    assert g.toggle(0.0)
    assert g.update(RawInput(throttle=0.5), 0.0, True) == RawInput(throttle=0.5)
    assert g.reverse
    assert g.toggle(0.0)
    assert not g.reverse


def test_brake_pressed_again_after_a_stop_reverses_and_throttle_ends_it() -> None:
    g = Gearbox()
    g.update(RawInput(brake=1.0), 30.0, True)
    g.update(RawInput(brake=1.0), 0.0, True)  # stopped, still holding the brake
    assert not g.reverse
    g.update(RawInput(), 0.0, True)
    assert g.update(RawInput(brake=0.8), 0.0, True) == RawInput(throttle=0.8)
    assert g.reverse
    # rolling back: the throttle pedal brakes first, then goes back to D
    assert g.update(RawInput(throttle=0.6), 15.0, True) == RawInput(brake=0.6)
    assert g.reverse
    assert g.update(RawInput(throttle=0.6), 1.0, True) == RawInput(throttle=0.6)
    assert not g.reverse


def test_letting_go_of_the_brake_on_the_move_does_not_arm_reverse() -> None:
    g = Gearbox()
    g.update(RawInput(), 30.0, True)
    g.update(RawInput(brake=1.0), 2.0, True)
    assert not g.reverse


def test_car_taking_over_puts_it_back_in_drive() -> None:
    g = Gearbox()
    g.toggle(0.0)
    raw = RawInput(brake=0.5)
    assert g.update(raw, 0.0, False) == raw
    assert not g.reverse
