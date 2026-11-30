import pytest

from rtdms_sim.controller import (
    InputConfig,
    InputShaper,
    RawInput,
    deadzone,
    expo_curve,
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
