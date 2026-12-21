from rtdms_distraction.eating import EatingParams, EatingRule, resolve

DT = 0.15  # pose sample period on the Pi


def feed(rule, t0, t1, near=False, food=0.0, cup=0.0, chew=False, phone=False):
    out, t = None, t0
    onsets = []
    while t < t1:
        out = rule.update(t, near, food, cup, chew, phone)
        if out["onset"]:
            onsets.append(round(t, 2))
        t += DT
    return out, onsets


def bite(rule, t, food=0.9, cup=0.05, chew=False):
    """Hand at the mouth for 1 s, then away for 2 s."""
    feed(rule, t, t + 1.0, near=True, food=food, cup=cup)
    return feed(rule, t + 1.0, t + 3.0, chew=chew)


def test_two_bites_turn_eating_on():
    r = EatingRule()
    out, on = bite(r, 0.0)
    assert not out["eating"] and out["bites"] == 1
    out, on = bite(r, 5.0)
    assert out["eating"] and on  # onset when the second visit closes


def test_one_bite_plus_chewing_turns_eating_on():
    r = EatingRule()
    out, _ = bite(r, 0.0, chew=True)
    assert out["eating"]


def test_one_bite_without_chewing_stays_off():
    r = EatingRule()
    out, _ = bite(r, 0.0)
    out, _ = feed(r, 3.0, 12.0)
    assert not out["eating"]


def test_sips_never_count_as_bites():
    r = EatingRule()
    for t in (0.0, 5.0, 10.0):
        out, _ = bite(r, t, food=0.3, cup=0.9, chew=True)
    assert not out["eating"] and out["bites"] == 0 and out["last_sip"] is not None


def test_food_too_close_to_cup_is_not_a_bite():
    r = EatingRule(EatingParams(margin=0.15))
    for t in (0.0, 5.0):
        out, _ = bite(r, t, food=0.55, cup=0.45)
    assert out["bites"] == 0


def test_hand_at_mouth_with_empty_hand_is_nothing():
    r = EatingRule()
    for t in (0.0, 5.0, 10.0):  # yawning / hand on face: model says empty
        out, _ = bite(r, t, food=0.1, cup=0.1)
    assert not out["eating"] and out["last_bite"] is None and out["last_sip"] is None


def test_phone_veto_blocks_bites():
    r = EatingRule()
    for t in (0.0, 5.0):
        feed(r, t, t + 1.0, near=True, food=0.9, phone=True)
        out, _ = feed(r, t + 1.0, t + 3.0, phone=True)
    assert not out["eating"] and out["bites"] == 0


def test_eating_turns_off_after_quiet_period():
    r = EatingRule(EatingParams(off_after_s=15.0, chew_off_s=5.0))
    bite(r, 0.0)
    out, _ = bite(r, 5.0)
    assert out["eating"]
    out, _ = feed(r, 8.0, 21.0)
    assert out["eating"]  # 13 s after the last bite
    out, _ = feed(r, 21.0, 25.0)
    assert not out["eating"]


def test_chewing_keeps_eating_on():
    r = EatingRule(EatingParams(off_after_s=15.0, chew_off_s=5.0))
    bite(r, 0.0)
    bite(r, 5.0)
    out, _ = feed(r, 8.0, 30.0, chew=True)
    assert out["eating"]


def test_sip_after_eating_ends_eating():
    r = EatingRule()
    bite(r, 0.0)
    out, _ = bite(r, 5.0)
    assert out["eating"]
    out, _ = bite(r, 10.0, food=0.1, cup=0.9)
    assert not out["eating"]


def test_resolve_never_reports_both():
    eat = {"t": 12.0, "eating": True, "last_bite": 10.0, "last_sip": None, "visit": None}
    assert resolve(True, eat) == (False, True)  # drinking model fired on the food
    assert resolve(True, dict(eat, last_sip=11.0)) == (True, False)
    assert resolve(False, eat) == (False, True)
    assert resolve(True, None) == (True, False)
    assert resolve(False, None) == (False, False)
    # no evidence at all but both on: drinking wins
    assert resolve(True, dict(eat, last_bite=None)) == (True, False)


def test_resolve_holds_drinking_during_a_first_bite():
    first = {"t": 1.0, "eating": False, "last_bite": None, "last_sip": None,
             "visit": {"food": 4, "cup": 0}}
    assert resolve(True, first) == (False, False)  # not drinking; eating not confirmed yet
    sip = dict(first, visit={"food": 0, "cup": 3})
    assert resolve(True, sip) == (True, False)


def test_resolve_old_bite_does_not_block_a_new_sip():
    eat = {"t": 60.0, "eating": False, "last_bite": 20.0, "last_sip": None, "visit": None}
    assert resolve(True, eat) == (True, False)


def test_params_from_dict_ignores_unknown_keys():
    p = EatingParams.from_dict({"min_bites": 3, "something_else": 1})
    assert p.min_bites == 3 and p.p_food == 0.5
