import math
import random

import pytest

from rtdms_sim.driving_metrics import DrivingMetrics, MetricsConfig, Sample, count_reversals

DT = 0.1
LANE = (41, 4)


def steady(t: float, rng: random.Random) -> tuple[float, float]:
    """Alert driving: small lane wander, small continuous corrections."""
    return 0.08 * math.sin(t / 7.0) + rng.gauss(0, 0.03), 0.004 * math.sin(t * 1.3) + rng.gauss(
        0, 0.001
    )


def weave(t: float, rng: random.Random) -> tuple[float, float]:
    """Drowsy driving: slow drift to the line, then a sharp correction."""
    phase = (t % 8.0) / 8.0
    offset = 0.95 * math.sin(2 * math.pi * phase)
    steer = 0.05 * math.cos(2 * math.pi * phase) + rng.gauss(0, 0.002)
    return offset, steer


def feed(
    m: DrivingMetrics,
    t0: float,
    seconds: float,
    shape,
    rng: random.Random,  # noqa: ANN001
    **kw: object,
) -> float:
    t = t0
    while t < t0 + seconds:
        off, st = shape(t, rng)
        m.update(
            Sample(
                t=t,
                offset_m=off,
                lane_key=kw.get("lane", LANE),  # type: ignore[arg-type]
                lane_width_m=3.5,
                steer=st,
                speed_kmh=100.0,
                driver_steering=bool(kw.get("driver", True)),
            )
        )
        t = round(t + DT, 6)
    return t


def test_count_reversals() -> None:
    assert count_reversals([0, 0.02, 0, 0.02, 0], 0.01) == 3
    assert count_reversals([0, 0.005, 0, 0.005], 0.01) == 0  # below the gap
    assert count_reversals([0, 0.1, 0.2, 0.3], 0.01) == 0  # one direction only
    assert count_reversals([0.3, 0.2, 0.1, 0.2], 0.05) == 1


def test_calibrating_until_the_baseline_is_complete() -> None:
    rng = random.Random(1)
    m = DrivingMetrics()
    feed(m, 0.0, 100.0, steady, rng)
    assert m.report is not None and m.report.quality == "calibrating"
    assert not m.report.baseline_done


def test_steady_driving_is_good_and_close_to_baseline() -> None:
    rng = random.Random(2)
    m = DrivingMetrics()
    t = feed(m, 0.0, 200.0, steady, rng)
    feed(m, t, 70.0, steady, rng)
    r = m.report
    assert r is not None and r.quality == "good" and r.baseline_done
    assert r.sdlp_m is not None and r.sdlp_m < 0.15
    assert r.sdlp_ratio is not None and 0.5 < r.sdlp_ratio < 1.6
    assert r.line_crossings_per_min == 0


def test_weaving_raises_sdlp_and_crossings() -> None:
    rng = random.Random(3)
    m = DrivingMetrics()
    t = feed(m, 0.0, 200.0, steady, rng)
    feed(m, t, 70.0, weave, rng)
    r = m.report
    assert r is not None and r.quality == "good"
    assert r.sdlp_m is not None and r.sdlp_m > 0.5
    assert r.sdlp_ratio is not None and r.sdlp_ratio > 3.0
    assert r.line_crossings_per_min is not None and r.line_crossings_per_min >= 5
    assert r.min_tlc_s is not None and r.min_tlc_s < 2.0


def test_intentional_lane_change_is_not_weaving() -> None:
    rng = random.Random(4)
    m = DrivingMetrics()
    t = feed(m, 0.0, 200.0, steady, rng)
    t = feed(m, t, 20.0, steady, rng)
    # drift right over 2 s, then the lane id changes and the offset wraps to the left side
    for i in range(20):
        m.update(Sample(t, 0.1 + 0.08 * i, LANE, 3.5, 0.01, 100.0, True))
        t = round(t + DT, 6)
    for i in range(20):
        m.update(Sample(t, -1.6 + 0.08 * i, (41, 5), 3.5, -0.01, 100.0, True))
        t = round(t + DT, 6)
    feed(m, t, 40.0, steady, rng, lane=(41, 5))
    r = m.report
    assert r is not None and r.line_crossings_per_min == 0
    assert r.sdlp_m is not None and r.sdlp_m < 0.2


def test_road_segment_change_is_not_a_lane_change() -> None:
    rng = random.Random(8)
    m = DrivingMetrics()
    t = feed(m, 0.0, 100.0, steady, rng, lane=(41, 4))
    feed(m, t, 100.0, steady, rng, lane=(6, 4))  # same lane, next road segment
    assert m.report is not None and m.report.baseline_done


def test_car_steering_pauses_the_window_and_the_verdict_holds() -> None:
    rng = random.Random(5)
    m = DrivingMetrics()
    t = feed(m, 0.0, 200.0, steady, rng)
    t = feed(m, t, 70.0, weave, rng)
    weaving_sdlp = m.report.sdlp_m if m.report else None
    t = feed(m, t, 120.0, steady, rng, driver=False)  # lane-keep assist steers for 2 minutes
    r = m.report
    assert r is not None and r.quality == "good"
    assert weaving_sdlp is not None and r.sdlp_m == pytest.approx(weaving_sdlp, abs=0.01)


def test_good_driving_after_weaving_clears_the_verdict() -> None:
    rng = random.Random(9)
    m = DrivingMetrics()
    t = feed(m, 0.0, 200.0, steady, rng)
    t = feed(m, t, 70.0, weave, rng)
    assert m.report is not None and m.report.sdlp_ratio is not None and m.report.sdlp_ratio > 3
    feed(m, t, 65.0, steady, rng)
    assert m.report is not None and m.report.sdlp_ratio is not None and m.report.sdlp_ratio < 1.6


def test_reports_once_a_second() -> None:
    rng = random.Random(6)
    m = DrivingMetrics(MetricsConfig(report_every_s=1.0))
    reports = 0
    t = 0.0
    for _ in range(100):  # 10 s at 10 Hz
        off, st = steady(t, rng)
        if m.update(Sample(t, off, LANE, 3.5, st, 100.0, True)) is not None:
            reports += 1
        t = round(t + DT, 6)
    assert reports == 10


def test_report_json_is_rounded_and_plain() -> None:
    rng = random.Random(7)
    m = DrivingMetrics()
    feed(m, 0.0, 5.0, steady, rng)
    j = m.report.to_json() if m.report else {}
    assert j["quality"] == "calibrating" and isinstance(j["valid_fraction"], float)
