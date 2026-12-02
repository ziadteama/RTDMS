"""Driving-behaviour (vehicle) input: may alert on its own, escalates with the camera."""

from dms_fusion import AlertPattern, decide, vehicle_signals
from dms_fusion.emergency import EmergencyStage, EmergencyStatus

STEADY = {"quality": "good", "sdlp_m": 0.12, "sdlp_ratio": 1.1, "reversals_per_min": 7.0,
          "reversal_ratio": 1.0, "line_crossings_per_min": 0.0}
WEAVING = {**STEADY, "sdlp_m": 0.7, "sdlp_ratio": 4.3}
REVERSALS = {**STEADY, "reversals_per_min": 39.0, "reversal_ratio": 5.9}
DEPARTING = {**STEADY, "line_crossings_per_min": 4.0}


def test_steady_driving_says_nothing() -> None:
    d = decide(vehicle=STEADY)
    assert d.pattern is AlertPattern.NONE and d.reasons == []


def test_weaving_alone_is_a_drowsiness_alert() -> None:
    d = decide(vehicle=WEAVING)
    assert d.pattern is AlertPattern.REPEATED and d.reasons == ["vehicle weaving"]
    assert decide(vehicle=REVERSALS).pattern is AlertPattern.REPEATED


def test_lane_departures_alone_beep() -> None:
    d = decide(vehicle=DEPARTING)
    assert d.pattern is AlertPattern.SHORT_BEEP and d.reasons == ["lane departures"]


def test_drowsy_eyes_plus_weaving_escalates() -> None:
    eyes_only = decide(face={"state": "drowsy"})
    both = decide(face={"state": "drowsy"}, vehicle=WEAVING)
    assert eyes_only.pattern is AlertPattern.REPEATED
    assert both.pattern is AlertPattern.CONTINUOUS
    assert both.reasons == ["face drowsy", "vehicle weaving"]


def test_looking_away_plus_departures_escalates() -> None:
    d = decide(face={"state": "distracted"}, vehicle=DEPARTING)
    assert d.pattern is AlertPattern.REPEATED


def test_only_good_quality_counts() -> None:
    for quality in ("calibrating", "insufficient", "assisted", None):
        assert vehicle_signals({**WEAVING, **DEPARTING, "quality": quality}) == (False, False)
    assert decide(vehicle={**WEAVING, "quality": "assisted"}).pattern is AlertPattern.NONE


def test_ratio_needs_an_absolute_floor() -> None:
    # a very steady baseline: tripled SDLP is still tight lane keeping
    assert vehicle_signals({**STEADY, "sdlp_m": 0.2, "sdlp_ratio": 3.0}) == (False, False)
    assert vehicle_signals({**STEADY, "reversals_per_min": 12.0, "reversal_ratio": 4.0}) == (
        False, False)


def test_malformed_values_are_ignored() -> None:
    bad = {"quality": "good", "sdlp_m": "high", "sdlp_ratio": True, "line_crossings_per_min": None}
    assert vehicle_signals(bad) == (False, False)


def test_vehicle_does_not_mask_phone_or_emergency() -> None:
    d = decide(phone={"call": True}, vehicle=WEAVING)
    assert d.pattern is AlertPattern.CONTINUOUS and "phone call" in d.reasons
    em = EmergencyStatus(EmergencyStage.EMERGENCY, "emergency: unresponsive")
    d = decide(vehicle=WEAVING, emergency=em)
    assert d.pattern is AlertPattern.MAX and d.emergency == "unresponsive"


def test_no_vehicle_report_keeps_old_behaviour() -> None:
    assert decide(face={"state": "drowsy"}).pattern is AlertPattern.REPEATED
    assert decide(face={"state": "distracted"}).pattern is AlertPattern.SHORT_BEEP


def test_vehicle_crash_is_an_emergency_at_once() -> None:
    d = decide(vehicle={"quality": "insufficient", "crash": True})  # no baseline needed
    assert d.pattern is AlertPattern.MAX and d.emergency == "crash"
    assert d.reasons[0] == "vehicle crash"
    assert decide(vehicle={**STEADY, "crash": False}).emergency is None
    assert decide(vehicle={**STEADY, "crash": "yes"}).emergency is None  # only a real True
