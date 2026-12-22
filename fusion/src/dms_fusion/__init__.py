"""Minimal risk fusion for RTDMS (stub)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .emergency import EmergencyStage, EmergencyStatus


class AlertPattern(StrEnum):
    NONE = "none"
    SHORT_BEEP = "short_beep"
    REPEATED = "repeated"
    CONTINUOUS = "continuous"
    MAX = "max"


@dataclass(frozen=True, slots=True)
class FusionDecision:
    pattern: AlertPattern
    reasons: list[str] = field(default_factory=list)
    emergency: str | None = None  # "unresponsive" (emergency monitor) or "crash" (vehicle)


def decide(
    *,
    face: dict[str, object] | None = None,
    phone: dict[str, object] | None = None,
    physiology: dict[str, object] | None = None,
    emergency: EmergencyStatus | None = None,
    break_due: bool = False,
    vehicle: dict[str, object] | None = None,
) -> FusionDecision:
    """Map model reports → alert pattern. Thresholds are stubs until calibrated."""
    reasons: list[str] = []
    pattern = AlertPattern.NONE
    weaving, departures = vehicle_signals(vehicle)

    if phone:
        # The IR pipeline (models/distraction hybrid) already debounces: `call` / `texting` are
        # booleans that are true only after a sustained detection, so they alert directly.
        # Eating / drinking: only the debounced `eating_drinking` flag of the held-object check
        # (hand at the mouth + cup or food, sustained) alerts, at the drowsy level. D28 kept it out
        # until validated; the user asked for it on 2026-12-16 (the car slows and keeps right).
        # Raw scores (`drinking`, `food_p`, ...) still never alert.
        for action in ("call", "texting"):
            if phone.get(action) is True:
                pattern = AlertPattern.CONTINUOUS
                reasons.append(f"phone {action}")
        phone_score = phone.get("phone_score")
        sustained = float(phone.get("sustained_phone_ms") or 0.0)
        if isinstance(phone_score, (int, float)) and phone_score >= 0.55 and sustained >= 300:
            pattern = AlertPattern.CONTINUOUS
            reasons.append("phone sustained")
        if phone.get("eating_drinking") is True:
            pattern = max_pattern(pattern, AlertPattern.REPEATED)
            reasons.append("eating or drinking")

    state = str(face.get("state") or "") if face else ""
    if state == "drowsy":
        pattern = max_pattern(pattern, AlertPattern.REPEATED)
        reasons.append("face drowsy")
    elif state == "distracted" and pattern is AlertPattern.NONE:
        pattern = AlertPattern.SHORT_BEEP
        reasons.append("face distracted")

    # Driving behaviour (lane position, steering) from the vehicle: may alert on its own (user
    # decision, Subsystems/CARLA Driving Simulation Plan.md) and escalates when the camera agrees.
    if weaving:
        level = AlertPattern.CONTINUOUS if state == "drowsy" else AlertPattern.REPEATED
        pattern = max_pattern(pattern, level)
        reasons.append("vehicle weaving")
    if departures:
        level = AlertPattern.REPEATED if state == "distracted" else AlertPattern.SHORT_BEEP
        pattern = max_pattern(pattern, level)
        reasons.append("lane departures")

    # `physiology` is accepted but does not change alerts. Heart-rate fatigue scores were no
    # better than elapsed drive time on MPD-DF (Subsystems/Physiology Decision Log.md), so a
    # physiology-only beep or a "physio confirms" escalation would be a guess. Heart rate returns
    # only as a shadow-mode score and an emergency vital-sign check (physiology pivot plan).
    del physiology

    if break_due and pattern is AlertPattern.NONE:
        pattern = AlertPattern.SHORT_BEEP
        reasons.append("break reminder")

    flag = None
    if emergency is not None and emergency.stage is not EmergencyStage.NORMAL:
        pattern = AlertPattern.MAX
        reasons.insert(0, emergency.reason or "driver not responding")
        if emergency.stage is EmergencyStage.EMERGENCY:
            flag = "unresponsive"

    # A crash reported by the vehicle (collision sensor; the CARLA simulator today) is an
    # emergency at once, whatever the driver's state: the phone starts its crash SOS. It skips
    # the quality gate on purpose: a crash needs no driving baseline.
    if vehicle and vehicle.get("crash") is True:
        pattern = AlertPattern.MAX
        reasons.insert(0, "vehicle crash")
        flag = "crash"

    return FusionDecision(pattern=pattern, reasons=reasons, emergency=flag)


@dataclass(frozen=True, slots=True)
class VehicleThresholds:
    """Stub thresholds (simulator-derived, not yet calibrated on real drives)."""

    weave_sdlp_ratio: float = 2.5  # lane-position SD vs the driver's own baseline
    weave_sdlp_m: float = 0.35  # and in absolute terms, so a very steady baseline cannot trip it
    weave_reversal_ratio: float = 3.0  # steering reversals vs baseline
    weave_reversals_per_min: float = 20.0
    departures_per_min: float = 2.0  # wheel over a lane line, intentional lane changes excluded


VEHICLE = VehicleThresholds()


def _num(v: object) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def vehicle_signals(vehicle: dict[str, object] | None) -> tuple[bool, bool]:
    """(weaving, lane departures) from a vehicle report. Anything but quality "good" — still
    learning the baseline, too little data, or the car steering itself — says nothing."""
    if not vehicle or vehicle.get("quality") != "good":
        return False, False
    t = VEHICLE
    sdlp, sdlp_r = _num(vehicle.get("sdlp_m")), _num(vehicle.get("sdlp_ratio"))
    rev, rev_r = _num(vehicle.get("reversals_per_min")), _num(vehicle.get("reversal_ratio"))
    dep = _num(vehicle.get("line_crossings_per_min"))
    weaving = (
        sdlp is not None and sdlp_r is not None
        and sdlp >= t.weave_sdlp_m and sdlp_r >= t.weave_sdlp_ratio
    ) or (
        rev is not None and rev_r is not None
        and rev >= t.weave_reversals_per_min and rev_r >= t.weave_reversal_ratio
    )
    return weaving, dep is not None and dep >= t.departures_per_min


_ORDER = [
    AlertPattern.NONE,
    AlertPattern.SHORT_BEEP,
    AlertPattern.REPEATED,
    AlertPattern.CONTINUOUS,
    AlertPattern.MAX,
]


def max_pattern(a: AlertPattern, b: AlertPattern) -> AlertPattern:
    return a if _ORDER.index(a) >= _ORDER.index(b) else b


def stub_demo() -> None:
    d = decide(
        face={"state": "distracted"},
        phone={"phone_score": 0.8, "sustained_phone_ms": 500},
        physiology={"fatigue_probability": 0.2},
    )
    print(d.pattern.value, d.reasons)


if __name__ == "__main__":
    stub_demo()
