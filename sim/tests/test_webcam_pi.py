from rtdms_sim.fake_pi import FakePi
from rtdms_sim.webcam_pi import ClosureHold, driver_changes


def test_eyes_closed_only_with_a_face() -> None:
    assert driver_changes(True, True, "alert")["eyes_closed"] is True
    assert driver_changes(False, True, None)["eyes_closed"] is False


def test_states_map_to_driver_flags() -> None:
    assert driver_changes(True, False, "drowsy")["drowsy"] is True
    d = driver_changes(True, False, "distracted")
    assert d["distracted"] is True and d["drowsy"] is False
    assert driver_changes(True, False, "warning") == {
        "face": True,
        "eyes_closed": False,
        "drowsy": False,
        "distracted": False,
    }


def test_hold_survives_a_nod_and_flicker() -> None:
    h = ClosureHold()
    assert h.update(0.0, True, "closed", True, False) is True
    assert h.update(1.0, True, "unknown", False, False) is True  # head nodded past the gate
    assert h.update(2.0, True, "closing", True, False) is True
    assert h.update(2.1, True, "opening", True, False) is True  # one open frame is not waking
    assert h.update(2.2, True, "closed", True, False) is True


def test_hold_ends_when_eyes_open_face_lost_or_head_turns() -> None:
    h = ClosureHold(open_s=0.3)
    h.update(0.0, True, "closed", True, False)
    h.update(1.0, True, "open", True, False)
    assert h.update(1.31, True, "open", True, False) is False
    h.update(2.0, True, "closed", True, False)
    assert h.update(2.1, False, "unknown", False, False) is False
    h.update(3.0, True, "closed", True, False)
    assert h.update(3.1, True, "unknown", False, True) is False  # mirror check, not sleep


def test_never_closed_without_a_confirmed_closure() -> None:
    h = ClosureHold()
    assert h.update(0.0, True, "unknown", False, False) is False
    assert h.update(0.1, True, "closing", True, False) is False


def test_webcam_frames_keep_phone_keys() -> None:
    t = [0.0]
    pi = FakePi(clock=lambda: t[0])
    pi.set_driver({"call": True})
    pi.set_driver(driver_changes(True, True, "alert"))
    _, _, driver = pi.snapshot()
    assert driver["call"] is True and driver["eyes_closed"] is True


def test_sleep_with_a_nod_reaches_emergency() -> None:
    """Eyes shut, head drops after 3 s (eye channel invalid): 8 s → MAX, +20 s → EMERGENCY."""
    t = [0.0]
    pi = FakePi(clock=lambda: t[0])
    h = ClosureHold()
    for i in range(400):  # 40 s at 10 Hz
        t[0] = i / 10
        nodded = t[0] >= 3.0
        closed = h.update(t[0], True, "unknown" if nodded else "closed", not nodded, False)
        pi.set_driver(driver_changes(True, closed, "drowsy"))
        pi.step()
    alert = pi.snapshot()[0]
    assert alert["pattern"] == "max" and alert.get("emergency")
