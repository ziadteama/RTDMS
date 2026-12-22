"""What the car does about the Pi's alert. Pure state over injected time (no CARLA, no pygame).

Reaction ladder (plan note, "Reaction ladder"):
  none / short_beep      -> NORMAL     driver drives (looking away: buzzer + voice only)
  repeated               -> CAPPED     drowsy, eating / drinking: speed limited to 80 km/h, the
                                       car moves to the rightmost lane and lane-keep assist holds it
  continuous             -> CAPPED     phone call / texting: the same at 60 km/h
  max (eyes shut 8 s)    -> PULLOVER   car moves to the rightmost lane and stops, hazards on
                                       (the SOS still waits for fusion's EMERGENCY, 10-20 s later)
  pull-over finished     -> STOPPED    park brake, hazards, doors unlocked

With `pull_over_on_max=False` (the first ladder) MAX only holds the lane (WAITING: 50 km/h,
hazards) and the pull-over waits for EMERGENCY. Changed on 2026-12-01 at the user's request: a
driver who does not respond should be brought to a stop at once, not driven on for 20 s more.
Pulling over is reversible (steer with the eyes open); the SOS call is what needs the wait.

Rules:
- An offline or missing DMS never *starts* an action ("never act on old data").
- Once the car is in control (WAITING / PULLOVER / STOPPED) only a takeover hands it back, so a
  dropped link cannot return the wheel to a driver whose eyes may be shut. WAITING may still
  escalate to PULLOVER.
- Takeover = a deliberate steering input while the eyes are open (user decision 3). Eyes come
  from the camera; if the camera is unknown but fusion has already cleared, that counts. If the
  DMS is offline it cannot judge the eyes, so steering alone counts.
- After a takeover, the alert episode that caused it may not take control again; a new episode
  (e.g. the escalation to emergency) can.
- Lane-keep assist (CAPPED): when the driver's hands are off the stick the car holds the lane;
  any real steering input wins. Hands off, the assist also signals and changes lanes right, one
  lane at a time when the next lane is clear, until the rightmost lane (user request 2026-12-16:
  a drowsy, eating or phoning driver should be kept right and slow, not only capped). Without
  it, a driver whose eyes shut drifts unsteered for the 8 s it takes to reach WAITING; at
  100 km/h that left the lane in the scenario runs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .bridge import PiState


class Mode(StrEnum):
    NORMAL = "normal"
    CAPPED = "speed limited"
    WAITING = "holding lane"
    PULLOVER = "pulling over"
    STOPPED = "stopped"


CAR_IN_CONTROL = (Mode.WAITING, Mode.PULLOVER, Mode.STOPPED)


@dataclass(frozen=True, slots=True)
class ReactionConfig:
    caps_kmh: dict[str, float] = field(
        default_factory=lambda: {"repeated": 80.0, "continuous": 60.0}
    )
    waiting_speed_kmh: float = 50.0
    pull_over_on_max: bool = True  # False: MAX holds the lane, EMERGENCY starts the pull-over
    takeover_steer: float = 0.3  # |stick| after the deadzone
    takeover_hold_s: float = 0.4


@dataclass(frozen=True, slots=True)
class Reaction:
    mode: Mode
    speed_cap_kmh: float | None = None
    hazards: bool = False
    car_steers: bool = False
    hand_brake: bool = False
    lane_assist: bool = False  # hands off the stick → the car holds the lane
    keep_right: bool = False  # lane assist also moves the car to the rightmost lane
    took_over: bool = False  # True on the update where the driver took the car back


class ReactionMachine:
    def __init__(self, config: ReactionConfig | None = None) -> None:
        self.config = config or ReactionConfig()
        self.mode = Mode.NORMAL
        self._latched_episode: int | None = None
        self._steer_since: float | None = None

    def update(
        self, now: float, pi: PiState | None, steer: float, pullover_done: bool = False
    ) -> Reaction:
        cfg = self.config
        online = pi is not None and pi.online
        took_over = False

        if self.mode in CAR_IN_CONTROL and self._takeover(now, pi, online, steer):
            self._latched_episode = pi.episode if online and pi is not None else None
            self.mode, took_over = Mode.NORMAL, True

        if (
            online
            and pi is not None
            and self._latched_episode is not None
            and (pi.episode != self._latched_episode or pi.rank < 4)
        ):
            self._latched_episode = None
        latched = self._latched_episode is not None

        if self.mode is Mode.PULLOVER:
            if pullover_done:
                self.mode = Mode.STOPPED
        elif self.mode is Mode.STOPPED:
            pass
        elif online and pi is not None and pi.emergency and not latched:
            self.mode = Mode.PULLOVER
        elif self.mode is Mode.WAITING:
            pass  # only a takeover or the escalation above ends it
        elif online and pi is not None and pi.rank == 4 and not latched:
            self.mode = Mode.PULLOVER if cfg.pull_over_on_max else Mode.WAITING
        elif online and pi is not None and pi.pattern in cfg.caps_kmh:
            self.mode = Mode.CAPPED
        else:
            self.mode = Mode.NORMAL
        return self._reaction(pi, took_over)

    def _takeover(self, now: float, pi: PiState | None, online: bool, steer: float) -> bool:
        if not online or pi is None:
            eyes_ok = True  # DMS cannot judge: a deliberate steer is the only signal left
        elif pi.eyes_open is not None:
            eyes_ok = pi.eyes_open
        else:
            eyes_ok = pi.rank < 4  # no camera reading, but fusion already saw a response
        if abs(steer) >= self.config.takeover_steer and eyes_ok:
            if self._steer_since is None:
                self._steer_since = now
            if now - self._steer_since >= self.config.takeover_hold_s:
                self._steer_since = None
                return True
        else:
            self._steer_since = None
        return False

    def _reaction(self, pi: PiState | None, took_over: bool) -> Reaction:
        m = self.mode
        if m is Mode.CAPPED and pi is not None:
            return Reaction(
                m,
                speed_cap_kmh=self.config.caps_kmh[pi.pattern],
                lane_assist=True,
                keep_right=True,
                took_over=took_over,
            )
        if m is Mode.WAITING:
            return Reaction(m, self.config.waiting_speed_kmh, hazards=True, car_steers=True)
        if m is Mode.PULLOVER:
            return Reaction(m, hazards=True, car_steers=True)
        if m is Mode.STOPPED:
            return Reaction(m, 0.0, hazards=True, car_steers=True, hand_brake=True)
        return Reaction(Mode.NORMAL, took_over=took_over)
