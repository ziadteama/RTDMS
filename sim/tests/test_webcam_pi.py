from rtdms_sim.fake_pi import FakePi
from rtdms_sim.webcam_pi import driver_changes


def test_eyes_closed_only_with_a_face() -> None:
    assert driver_changes(True, "closed", "alert")["eyes_closed"] is True
    assert driver_changes(False, "closed", None)["eyes_closed"] is False
    assert driver_changes(True, "closing", "alert")["eyes_closed"] is False


def test_states_map_to_driver_flags() -> None:
    assert driver_changes(True, "open", "drowsy")["drowsy"] is True
    d = driver_changes(True, "unknown", "distracted")
    assert d["distracted"] is True and d["drowsy"] is False
    assert driver_changes(True, "open", "warning") == {
        "face": True,
        "eyes_closed": False,
        "drowsy": False,
        "distracted": False,
    }


def test_webcam_frames_keep_phone_keys() -> None:
    t = [0.0]
    pi = FakePi(clock=lambda: t[0])
    pi.set_driver({"call": True})
    pi.set_driver(driver_changes(True, "closed", "alert"))
    _, _, driver = pi.snapshot()
    assert driver["call"] is True and driver["eyes_closed"] is True


def test_closed_eyes_from_webcam_reach_max() -> None:
    t = [0.0]
    pi = FakePi(clock=lambda: t[0])
    for i in range(100):  # 10 s at 10 Hz
        t[0] = i / 10
        pi.set_driver(driver_changes(True, "closed", "drowsy"))
        pi.step()
    assert pi.snapshot()[0]["pattern"] == "max"
