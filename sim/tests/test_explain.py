from rtdms_sim.bridge import PiState
from rtdms_sim.explain import Announcer, actions, describe, known_phrases
from rtdms_sim.pullover import MoveCommand, MovePhase
from rtdms_sim.reactions import Mode, Reaction


def pi(pattern: str, *reasons: str, emergency: bool = False) -> PiState:
    return PiState(online=True, pattern=pattern, reasons=reasons, emergency=emergency, face=True)


CAPPED80 = Reaction(Mode.CAPPED, 80.0, lane_assist=True, keep_right=True)
CAPPED60 = Reaction(Mode.CAPPED, 60.0, lane_assist=True, keep_right=True)
NORMAL = Reaction(Mode.NORMAL)
MOVING = MoveCommand(MovePhase.CHANGE, 1, True, 2)
DONE = MoveCommand(MovePhase.DONE, 0, False, 0)


def test_gaze_away_is_a_warning_with_voice() -> None:
    s = describe(NORMAL, pi("short_beep", "face distracted"))
    assert s is not None and s.gaze and s.urgent
    assert s.intro == "You are looking away. Please look at the road."
    assert s.repeat_s and s.repeat


def test_each_cause_explains_the_keep_right() -> None:
    for reasons, reaction, seen, cap in [
        (("face drowsy",), CAPPED80, "Drowsiness detected", "80"),
        (("eating or drinking",), CAPPED80, "Eating or drinking detected", "80"),
        (("phone call",), CAPPED60, "Phone call detected", "60"),
        (("phone call", "face drowsy"), CAPPED60, "Phone call detected", "60"),
    ]:
        s = describe(reaction, pi("repeated", *reasons), MOVING, assisting=True)
        assert s is not None and not s.gaze
        assert s.title == f"{seen} - keeping right, max {cap} km/h"
        assert s.intro is not None and "Moving to the right lane" in s.intro
        assert f"Speed limited to {cap}" in s.intro
        assert "lane assist ON" in s.detail and "(2 to go)" in s.detail


def test_announcer_speaks_on_start_change_reminder_and_clear() -> None:
    a = Announcer()
    p = pi("repeated", "face drowsy")
    said = a.update(0.0, describe(CAPPED80, p, MOVING))
    assert said is not None and said[0].startswith("Drowsiness detected.")
    assert a.update(1.0, describe(CAPPED80, p, MOVING)) is None  # same situation: quiet
    said = a.update(8.0, describe(CAPPED80, p, DONE))
    assert said == ("Now in the right lane. Lane assist is holding the lane.", False)
    said = a.update(40.0, describe(CAPPED80, p, DONE))  # reminder after 30 s
    assert said == ("Drowsiness detected. Please take a break soon.", False)
    said = a.update(41.0, describe(NORMAL, PiState(online=True)))
    assert said == ("All clear. Speed limit lifted. You have full control.", False)


def test_announcer_new_cause_starts_over() -> None:
    a = Announcer()
    a.update(0.0, describe(CAPPED80, pi("repeated", "face drowsy"), MOVING))
    said = a.update(1.0, describe(CAPPED60, pi("continuous", "phone call"), MOVING))
    assert said is not None and said[0].startswith("Phone call detected.")


def test_gaze_reminder_repeats() -> None:
    a = Announcer()
    p = pi("short_beep", "face distracted")
    assert a.update(0.0, describe(NORMAL, p)) is not None
    assert a.update(3.0, describe(NORMAL, p)) is None
    assert a.update(6.5, describe(NORMAL, p)) == ("Please look at the road.", True)


def test_pullover_announces_the_sos() -> None:
    a = Announcer()
    r = Reaction(Mode.PULLOVER, hazards=True, car_steers=True)
    said = a.update(0.0, describe(r, pi("max", "driver not responding"), pullover_phase="braking"))
    assert said is not None and said[1] and "stopping in the right lane" in said[0]
    said = a.update(1.0, describe(r, pi("max", emergency=True)))
    assert said == ("Emergency. Sending S O S from the phone.", True)


def test_actions_list_what_the_car_does() -> None:
    items = actions(CAPPED80, pi("repeated", "face drowsy"), 100.0, MOVING, assisting=True)
    names = [i[0] for i in items]
    assert names == ["Speed limit", "Lane assist", "Keep right", "Indicator", "Buzzer"]
    assert "slowing down" in items[0][1] and items[1][1] == "ON - holding the lane"
    assert actions(NORMAL, PiState(online=True), 90.0) == []


def test_known_phrases_cover_the_capped_intros() -> None:
    phrases = known_phrases()
    s = describe(CAPPED60, pi("continuous", "phone call"), DONE)
    assert s is not None and s.intro in phrases and s.update in phrases


def test_flipping_alerts_are_not_explained_twice() -> None:
    a = Announcer()
    gaze, drink = pi("short_beep", "face distracted"), pi("repeated", "eating or drinking")
    assert a.update(0.0, describe(CAPPED80, drink, DONE)) is not None
    assert a.update(1.0, describe(NORMAL, gaze)) is not None
    assert a.update(2.0, describe(CAPPED80, drink, DONE)) is None  # back within 20 s: quiet
    assert a.update(3.0, describe(NORMAL, gaze)) is None
    assert a.update(30.0, describe(CAPPED80, drink, DONE)) is not None  # long after: again
