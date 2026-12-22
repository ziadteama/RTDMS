from rtdms_sim.bridge import PiState
from rtdms_sim.reactions import Mode, ReactionConfig, ReactionMachine


def pi(
    pattern: str = "none",
    *,
    emergency: bool = False,
    episode: int = 1,
    eyes_open: bool | None = True,
    online: bool = True,
) -> PiState:
    return PiState(
        online=online,
        pattern=pattern,
        emergency=emergency,
        episode=episode,
        face=True,
        eyes_open=eyes_open,
    )


def test_ladder() -> None:
    m = ReactionMachine()
    assert m.update(0, pi("none"), 0).mode is Mode.NORMAL
    assert m.update(1, pi("short_beep"), 0).mode is Mode.NORMAL
    r = m.update(2, pi("repeated"), 0)
    assert r.mode is Mode.CAPPED and r.speed_cap_kmh == 80 and r.lane_assist and r.keep_right
    assert not r.car_steers and not r.hazards
    r = m.update(3, pi("continuous"), 0)
    assert r.mode is Mode.CAPPED and r.speed_cap_kmh == 60
    assert m.update(4, pi("none"), 0).mode is Mode.NORMAL
    r = m.update(5, pi("max", eyes_open=False), 0)  # unresponsive: pull over at once
    assert r.mode is Mode.PULLOVER and r.hazards and r.car_steers
    r = m.update(6, pi("max", emergency=True, episode=2, eyes_open=False), 0)
    assert r.mode is Mode.PULLOVER
    r = m.update(7, pi("max", emergency=True, episode=2, eyes_open=False), 0, pullover_done=True)
    assert r.mode is Mode.STOPPED and r.hand_brake


def test_emergency_goes_straight_to_pullover() -> None:
    m = ReactionMachine()
    assert m.update(0, pi("max", emergency=True, eyes_open=False), 0).mode is Mode.PULLOVER


def test_offline_or_missing_dms_never_starts_an_action() -> None:
    m = ReactionMachine()
    assert m.update(0, None, 0).mode is Mode.NORMAL
    assert m.update(1, pi("max", emergency=True, online=False), 0).mode is Mode.NORMAL


def test_car_keeps_control_when_the_link_drops() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", eyes_open=False), 0)
    assert m.update(1, pi(online=False), 0).mode is Mode.PULLOVER
    assert m.update(2, None, 0).mode is Mode.PULLOVER


def test_waiting_does_not_end_by_itself_when_fusion_clears() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", eyes_open=False), 0)
    assert m.update(1, pi("none", eyes_open=False), 0).mode is Mode.PULLOVER  # e.g. watch ACK


def test_takeover_needs_eyes_open_and_a_held_steer() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", eyes_open=False), 0)
    # steering with the eyes shut: no takeover
    for t in (1.0, 1.2, 1.4, 1.6):
        assert m.update(t, pi("max", eyes_open=False), 0.8).mode is Mode.PULLOVER
    # eyes open but only a twitch (shorter than the hold): no takeover
    m.update(2.0, pi("max"), 0.8)
    m.update(2.2, pi("max"), 0.0)
    assert m.mode is Mode.PULLOVER
    # small stick movement: no takeover
    for t in (3.0, 3.5, 4.0):
        assert m.update(t, pi("max"), 0.1).mode is Mode.PULLOVER
    # deliberate steer, eyes open, held 0.4 s
    m.update(5.0, pi("max"), -0.5)
    r = m.update(5.4, pi("max"), -0.5)
    assert r.mode is Mode.NORMAL and r.took_over


def test_brake_alone_is_not_a_takeover() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", emergency=True, eyes_open=True), 0)
    for t in (1.0, 2.0, 3.0):
        assert m.update(t, pi("max", emergency=True), 0.0).mode is Mode.PULLOVER


def test_same_episode_does_not_retake_control_after_takeover() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", episode=3, eyes_open=False), 0)
    m.update(1.0, pi("max", episode=3), 0.6)
    assert m.update(1.5, pi("max", episode=3), 0.6).mode is Mode.NORMAL
    # the alert is still held by the Pi's policy for a few seconds: car stays with the driver
    assert m.update(3.0, pi("max", episode=3), 0).mode is Mode.NORMAL
    # escalation = new episode: the car acts again
    assert (
        m.update(4.0, pi("max", emergency=True, episode=4, eyes_open=False), 0).mode
        is Mode.PULLOVER
    )


def test_latch_clears_when_the_alert_ends() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", episode=3, eyes_open=False), 0)
    m.update(1.0, pi("max", episode=3), 0.6)
    m.update(1.5, pi("max", episode=3), 0.6)
    m.update(5.0, pi("none", episode=3), 0)
    assert m.update(20.0, pi("max", episode=3, eyes_open=False), 0).mode is Mode.PULLOVER


def test_offline_takeover_by_steering_alone() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", emergency=True, eyes_open=False), 0, pullover_done=False)
    m.update(1, pi("max", emergency=True, eyes_open=False), 0, pullover_done=True)
    assert m.mode is Mode.STOPPED
    m.update(2.0, None, 0.7)
    assert m.update(2.5, None, 0.7).mode is Mode.NORMAL


def test_camera_unknown_falls_back_to_fusion_cleared() -> None:
    m = ReactionMachine()
    m.update(0, pi("max", eyes_open=None), 0)
    m.update(1.0, pi("max", eyes_open=None), 0.6)
    assert m.update(1.5, pi("max", eyes_open=None), 0.6).mode is Mode.PULLOVER
    m.update(2.0, pi("none", eyes_open=None), 0.6)
    assert m.update(2.5, pi("none", eyes_open=None), 0.6).mode is Mode.NORMAL


def test_first_ladder_holds_the_lane_until_emergency() -> None:
    m = ReactionMachine(ReactionConfig(pull_over_on_max=False))
    r = m.update(0, pi("max", eyes_open=False), 0)
    assert r.mode is Mode.WAITING and r.hazards and r.car_steers and r.speed_cap_kmh == 50
    assert m.update(1, pi("none", eyes_open=False), 0).mode is Mode.WAITING
    r = m.update(2, pi("max", emergency=True, episode=2, eyes_open=False), 0)
    assert r.mode is Mode.PULLOVER
