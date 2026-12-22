"""What is happening, in words: the banner, the spoken line and the car-actions list.

Pure (no pygame, no CARLA): `describe()` turns the DMS state and the car's reaction into one
`Situation`; `Announcer` decides when a line is spoken (new situation, a change inside it, or a
reminder while it lasts); `actions()` lists everything the car is doing right now.
"""

from __future__ import annotations

from dataclasses import dataclass

from .bridge import PiState
from .pullover import MoveCommand, MovePhase
from .reactions import Mode, Reaction

RED = (200, 30, 30)
GREEN = (40, 140, 70)
AMBER = (230, 160, 20)
PATTERN_COLOR = {
    "short_beep": (230, 200, 40),
    "repeated": (240, 140, 30),
    "continuous": (235, 90, 30),
    "max": (215, 40, 40),
}
BUZZER_TEXT = {
    "short_beep": "one beep every 3 s",
    "repeated": "fast beeps + wrist vibration",
    "continuous": "continuous tone",
    "max": "two-tone alarm + wrist vibration",
}

# reason from fusion → (what was seen, what the driver should do); first match is the main cause
CAUSES: list[tuple[str, str, str]] = [
    ("phone call", "Phone call detected", "Please put the phone down."),
    ("phone texting", "Texting detected", "Please put the phone down."),
    ("phone sustained", "Phone in use", "Please put the phone down."),
    ("eating or drinking", "Eating or drinking detected", "Please keep both hands on the wheel."),
    ("face drowsy", "Drowsiness detected", "Please take a break soon."),
    ("vehicle weaving", "The car is weaving in its lane", "Please concentrate on the road."),
    ("lane departures", "Repeated lane departures", "Please stay in your lane."),
    ("face distracted", "Looking away from the road", "Please look at the road."),
]


@dataclass(frozen=True, slots=True)
class Situation:
    group: str  # a new group is announced with `intro`
    key: str  # a change of key inside the group is announced with `update`
    title: str
    detail: str
    color: tuple[int, int, int]
    intro: str | None = None
    update: str | None = None
    repeat: str | None = None  # said again every `repeat_s` while the situation lasts
    repeat_s: float | None = None
    urgent: bool = False  # cuts into whatever is being said
    gaze: bool = False  # the eyes-on-the-road warning (flashing frame on screen)


def cause(pi: PiState | None) -> tuple[str, str, str] | None:
    reasons = pi.reasons if pi is not None and pi.online else ()
    for c in CAUSES:
        if c[0] in reasons:
            return c
    return None


def describe(
    reaction: Reaction,
    pi: PiState | None,
    move: MoveCommand | None = None,
    pullover_phase: str = "",
    assisting: bool = False,
    took_over: bool = False,
    crash: str | None = None,
    position: str = "",
) -> Situation | None:
    """The one thing to tell the driver now (None = nothing to say)."""
    online = pi is not None and pi.online
    offline = "" if online else "  (DMS offline)"
    m = reaction.mode
    if crash is not None:
        return Situation(
            "crash",
            "crash",
            "Collision detected",
            f"Hit {crash} - the phone's crash SOS takes over",
            RED,
            intro="Collision detected. The phone is starting the crash S O S.",
            urgent=True,
        )
    if m is Mode.WAITING:
        return Situation(
            "waiting",
            "waiting",
            "Driver not responding - car is holding the lane",
            "Hazards on, slowing to 50 km/h. Open your eyes and steer to take over." + offline,
            RED,
            intro="Driver not responding. The car is holding the lane and slowing down. "
            "Open your eyes and steer to take over.",
            repeat="Open your eyes and steer to take over.",
            repeat_s=10.0,
            urgent=True,
        )
    if m is Mode.PULLOVER:
        sos = pi is not None and pi.emergency
        return Situation(
            "pullover",
            "pullover-sos" if sos else "pullover",
            "EMERGENCY - car is stopping in the rightmost lane"
            if sos
            else "Driver not responding - car is stopping in the rightmost lane",
            f"{pullover_phase} | "
            + (
                "SOS is being sent from the phone"
                if sos
                else "Open your eyes and steer to take over. No response: SOS next."
            )
            + offline,
            RED,
            intro="Driver not responding. The car is stopping in the right lane. "
            "Hazard lights on. Open your eyes and steer to take over.",
            update="Emergency. Sending S O S from the phone." if sos else None,
            repeat="Open your eyes and steer to take over.",
            repeat_s=12.0,
            urgent=True,
        )
    if m is Mode.STOPPED:
        return Situation(
            "stopped",
            "stopped",
            "Car stopped safely - hazards on, park brake set, doors unlocked",
            "Steer with eyes open to drive on." + position + offline,
            RED,
            intro="The car has stopped safely. Hazard lights on, park brake set, doors unlocked.",
        )
    if took_over:
        return Situation(
            "took-over",
            "took-over",
            "Driver took over",
            "Car control handed back",
            GREEN,
            intro="You have control again.",
        )
    c = cause(pi)
    if m is Mode.CAPPED and reaction.speed_cap_kmh is not None:
        seen, advice = (c[1], c[2]) if c else ("Driver alert", "Please concentrate on the road.")
        cap = f"{reaction.speed_cap_kmh:.0f}"
        done = move is None or move.phase is MovePhase.DONE
        lane = "in the rightmost lane" if done else (move.phase.value if move else "")
        if move is not None and not done and move.lanes_to_go:
            lane += f" ({move.lanes_to_go} to go)"
        assist = "lane assist ON" if assisting else "lane assist ready (you are steering)"
        intro = capped_intro(seen, advice, cap, done)
        return Situation(
            f"capped:{seen}:{cap}",
            f"capped:{seen}:{cap}:{'done' if done else 'moving'}",
            f"{seen} - keeping right, max {cap} km/h",
            f"{lane} | {assist} | {advice}",
            PATTERN_COLOR.get(pi.pattern if pi else "", AMBER),
            intro=intro,
            update="Now in the right lane. Lane assist is holding the lane." if done else None,
            repeat=f"{seen}. {advice}",
            repeat_s=30.0,
        )
    if not online or pi is None or pi.pattern == "none":
        return None
    if "break reminder" in pi.reasons:
        return Situation(
            "break",
            "break",
            "Time for a break",
            "You have been driving for a long time. Take the next exit and rest.",
            PATTERN_COLOR["short_beep"],
            intro="You have been driving for a long time. Time for a break.",
        )
    if c is not None and c[0] == "face distracted" and m is Mode.NORMAL:
        return Situation(
            "gaze",
            "gaze",
            "EYES ON THE ROAD",
            "You are looking away - the buzzer keeps going until you look at the road",
            AMBER,
            intro="You are looking away. Please look at the road.",
            repeat="Please look at the road.",
            repeat_s=6.0,
            urgent=True,
            gaze=True,
        )
    title = "EMERGENCY - driver unresponsive" if pi.emergency else (c[1] if c else "Driver alert")
    return Situation(
        f"alert:{pi.pattern}:{title}",
        f"alert:{pi.pattern}:{title}",
        title,
        ", ".join(pi.reasons),
        PATTERN_COLOR.get(pi.pattern, AMBER),
        intro=f"{title}. {c[2]}" if c else None,
    )


def capped_intro(seen: str, advice: str, cap: str, done: bool) -> str:
    where = "" if done else "Moving to the right lane. "
    return f"{seen}. {advice} {where}Lane assist on. Speed limited to {cap} kilometres per hour."


FIXED_PHRASES = [
    "Collision detected. The phone is starting the crash S O S.",
    "Driver not responding. The car is holding the lane and slowing down. "
    "Open your eyes and steer to take over.",
    "Open your eyes and steer to take over.",
    "Driver not responding. The car is stopping in the right lane. "
    "Hazard lights on. Open your eyes and steer to take over.",
    "Emergency. Sending S O S from the phone.",
    "The car has stopped safely. Hazard lights on, park brake set, doors unlocked.",
    "You have control again.",
    "You have been driving for a long time. Time for a break.",
    "You are looking away. Please look at the road.",
    "Please look at the road.",
    "Now in the right lane. Lane assist is holding the lane.",
    "All clear. Speed limit lifted. You have full control.",
]


def known_phrases(caps: tuple[str, ...] = ("80", "60")) -> list[str]:
    """Every line the sim may say with the default caps, to make the voice files up front."""
    out = list(FIXED_PHRASES)
    for _, seen, advice in CAUSES:
        out.append(f"{seen}. {advice}")
        out += [capped_intro(seen, advice, cap, done) for cap in caps for done in (False, True)]
    return out


class Announcer:
    """Speaks a situation once when it starts, once per change inside it, and as a reminder."""

    REINTRO_S = 20.0  # a situation back within this long is not explained again

    def __init__(self) -> None:
        self.group: str | None = None
        self.key: str | None = None
        self.last = 0.0
        self.intro_at: dict[str, float] = {}  # group -> when its intro was last said

    def update(self, now: float, s: Situation | None) -> tuple[str, bool] | None:
        """(text, urgent) to say now, or None."""
        if s is None:
            was, self.group, self.key = self.group, None, None
            if was is not None and was.startswith("capped:"):
                return "All clear. Speed limit lifted. You have full control.", False
            return None
        if s.group != self.group:
            self.group, self.key, self.last = s.group, s.key, now
            # fusion can flip between two alerts every second: explain each once, not each flip
            window = 5.0 if s.urgent else self.REINTRO_S  # urgent ones (gaze) come back sooner
            if not s.intro or now - self.intro_at.get(s.group, -1e9) < window:
                return None
            self.intro_at[s.group] = now
            return s.intro, s.urgent
        if s.key != self.key:
            self.key, self.last = s.key, now
            return (s.update, s.urgent) if s.update else None
        if s.repeat and s.repeat_s and now - self.last >= s.repeat_s:
            self.last = now
            return s.repeat, s.urgent
        return None


def actions(
    reaction: Reaction,
    pi: PiState | None,
    speed_kmh: float,
    move: MoveCommand | None = None,
    pullover_phase: str = "",
    assisting: bool = False,
) -> list[tuple[str, str, tuple[int, int, int]]]:
    """(what, state, colour) for every system acting now; empty when the driver just drives."""
    out: list[tuple[str, str, tuple[int, int, int]]] = []
    m, cap = reaction.mode, reaction.speed_cap_kmh
    if cap is not None and m is not Mode.STOPPED:
        braking = " - slowing down" if speed_kmh > cap + 2 else ""
        out.append(("Speed limit", f"{cap:.0f} km/h{braking}", PATTERN_COLOR["repeated"]))
    if reaction.car_steers:
        out.append(("Steering", "car in control", RED))
    elif reaction.lane_assist:
        state = "ON - holding the lane" if assisting else "ready - you are steering"
        out.append(("Lane assist", state, (90, 220, 120) if assisting else (200, 200, 200)))
    if move is not None:
        lane = move.phase.value + (f" ({move.lanes_to_go} to go)" if move.lanes_to_go else "")
        out.append(("Keep right", lane, (90, 220, 120) if move.phase is MovePhase.DONE else AMBER))
    if m is Mode.PULLOVER and pullover_phase:
        out.append(("Pull-over", pullover_phase, RED))
    if reaction.hazards:
        out.append(("Hazard lights", "ON", AMBER))
    elif move is not None and move.right_blinker:
        out.append(("Indicator", "right", AMBER))
    if reaction.hand_brake:
        out.append(("Park brake", "ON - doors unlocked", RED))
    if pi is not None and pi.online and pi.pattern in BUZZER_TEXT:
        out.append(("Buzzer", BUZZER_TEXT[pi.pattern], PATTERN_COLOR[pi.pattern]))
    if pi is not None and pi.online and pi.emergency:
        out.append(("SOS", "phone is calling for help", RED))
    return out
