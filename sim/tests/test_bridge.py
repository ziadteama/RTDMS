from typing import Any

from rtdms_sim.bridge import PiBridge, parse_alert, parse_camera, pi_urls


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def test_parse_alert_reads_the_pi_payload() -> None:
    d = {
        "pattern": "max",
        "reasons": ["driver not responding"],
        "t": 1.0,
        "t_src": "phone",
        "emergency": "unresponsive",
        "episode": 7,
    }
    assert parse_alert(d) == ("max", ("driver not responding",), True, 7)


def test_parse_alert_rejects_unknown_or_malformed() -> None:
    assert parse_alert({"pattern": "louder"}) is None
    assert parse_alert(["max"]) is None
    assert parse_alert({"pattern": "none", "episode": True}) == ("none", (), False, 0)


def test_parse_camera_eyes_open_needs_a_face_and_zero_closure() -> None:
    assert parse_camera({"face": True, "drowsiness": {"closure_ms": 0}}) == (True, True, 0.0)
    assert parse_camera({"face": True, "drowsiness": {"closure_ms": 900}}) == (True, False, 900.0)
    assert parse_camera({"face": False, "drowsiness": {"closure_ms": 0}}) == (False, None, 0.0)
    assert parse_camera({"face": True}) == (True, None, None)
    assert parse_camera({"fps": 12}) == (None, None, None)


def make(responses: dict[str, Any], clock: Clock) -> PiBridge:
    def fetch(url: str) -> Any:
        r = responses[url]
        if isinstance(r, Exception):
            raise r
        return r

    return PiBridge("A", "C", fetch=fetch, clock=clock, stale_s=1.0)


def test_state_is_online_while_fresh_then_offline() -> None:
    clock = Clock()
    b = make(
        {
            "A": {"pattern": "repeated", "reasons": ["face drowsy"]},
            "C": {"face": True, "drowsiness": {"closure_ms": 0}},
        },
        clock,
    )
    assert b.state().online is False  # nothing received yet: never guess
    b.poll_once()
    s = b.state()
    assert s.online and s.pattern == "repeated" and s.rank == 2 and s.eyes_open is True
    clock.t += 1.5
    s = b.state()
    assert not s.online and s.pattern == "none" and s.eyes_open is None


def test_failed_poll_keeps_the_last_value_until_it_goes_stale() -> None:
    clock = Clock()
    responses: dict[str, Any] = {"A": {"pattern": "max"}, "C": {"face": True}}
    b = make(responses, clock)
    b.poll_once()
    responses["A"] = OSError("timeout")
    responses["C"] = ValueError("bad json")
    clock.t += 0.5
    b.poll_once()
    assert b.state().pattern == "max"
    clock.t += 0.6
    assert b.state().online is False


def test_invalid_payload_does_not_overwrite_a_good_one() -> None:
    clock = Clock()
    responses: dict[str, Any] = {"A": {"pattern": "max", "emergency": "unresponsive"}, "C": {}}
    b = make(responses, clock)
    b.poll_once()
    responses["A"] = {"pattern": "garbage"}
    b.poll_once()
    assert b.state().emergency is True


def test_vehicle_report_is_sent_once_newest_only_and_failures_counted() -> None:
    clock = Clock()
    sent: list[tuple[str, dict[str, Any]]] = []
    fail = {"on": False}

    def send(url: str, payload: dict[str, Any]) -> None:
        if fail["on"]:
            raise OSError("down")
        sent.append((url, payload))

    b = PiBridge(
        "A", None, fetch=lambda u: {"pattern": "none"}, clock=clock, vehicle_url="V", send=send
    )
    b.send_vehicle({"quality": "calibrating", "n": 1})
    b.send_vehicle({"quality": "good", "n": 2})  # replaces the unsent one
    b.poll_once()
    b.poll_once()  # nothing new: nothing sent
    assert sent == [("V", {"quality": "good", "n": 2})] and b.vehicle_sent == 1
    fail["on"] = True
    b.send_vehicle({"quality": "good"})
    b.poll_once()  # a failed send never breaks polling
    assert b.vehicle_failed == 1 and b.state().online


def test_crash_goes_out_at_once_and_flags_reports_for_a_while() -> None:
    clock = Clock()
    sent: list[dict[str, Any]] = []
    b = PiBridge("A", None, fetch=lambda u: {"pattern": "none"}, clock=clock, vehicle_url="V",
                 send=lambda u, p: sent.append(p))
    b.send_vehicle({"quality": "good", "n": 1})
    b.poll_once()
    b.report_crash(hold_s=5.0)
    b.poll_once()  # sent at once, without waiting for the next driving report
    b.send_vehicle({"quality": "insufficient", "n": 2})
    b.poll_once()
    clock.t += 5.1
    b.send_vehicle({"quality": "insufficient", "n": 3})
    b.poll_once()
    assert sent == [{"quality": "good", "n": 1}, {"quality": "good", "n": 1, "crash": True},
                    {"quality": "insufficient", "n": 2, "crash": True},
                    {"quality": "insufficient", "n": 3}]


def test_no_vehicle_url_sends_nothing() -> None:
    sent: list[Any] = []
    b = PiBridge("A", None, fetch=lambda u: {"pattern": "none"}, send=lambda u, p: sent.append(p))
    b.send_vehicle({"quality": "good"})
    b.poll_once()
    assert sent == []


def test_vehicle_url_for() -> None:
    from rtdms_sim.bridge import vehicle_url_for

    assert vehicle_url_for("http://10.42.0.1:8090/alert") == "http://10.42.0.1:8090/vehicle"


def test_pi_urls() -> None:
    assert pi_urls("10.42.0.1") == ("http://10.42.0.1:8090/alert", "http://10.42.0.1:8080/status")
    assert pi_urls("fe80::1")[0] == "http://[fe80::1]:8090/alert"
