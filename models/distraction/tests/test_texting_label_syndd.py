import json

import pytest
import texting_label_syndd as s


def test_driver_split_disjoint_from_val_and_test():
    if not (s.BASE / "syndd/manifest.json").exists():
        pytest.skip("manifest absent")
    train = s.check_split()  # asserts internally; reads manifest metadata only
    data = json.loads((s.BASE / "syndd/manifest.json").read_text())["videos"].values()
    held = {v["driver"] for v in data if v["split"] in ("val", "test")}
    assert train and not set(train) & held


def test_kind_at():
    ev = [[10, 30, 5], [40, 50, 4], [60, 70, 0]]
    assert s.kind_at(ev, 20)[0] == "P_INT"
    assert s.kind_at(ev, 45)[0] == "OBJ"
    assert s.kind_at(ev, 65)[0] == "REST"
    assert s.kind_at(ev, 31)[0] is None  # within margin of a phone event
    assert s.kind_at(ev, 100) == ("REST", "unannotated")


def test_plan_balance_and_cap():
    pools = {f"d{i}": {k: [(f"v{i}", t, "x") for t in range(500)] for k in s.KINDS}
             for i in range(8)}
    picks = s.plan(pools, 800)
    assert len(picks) <= 800
    for kind, w in s.WEIGHTS.items():
        share = sum(p[1] == kind for p in picks) / len(picks)
        assert abs(share - w) < 0.03
    per = {d: sum(p[0] == d for p in picks) for d in pools}
    assert max(per.values()) - min(per.values()) <= 1


def test_false_zone_needs_several_drivers():
    box = (100, 100, 200, 200)
    one = [("a", box)] * 10
    assert s.find_false_zone(one, 20) is None
    many = [(d, box) for d in "abc" for _ in range(3)]
    zone = s.find_false_zone(many, 20)
    assert zone[:4] == [100, 100, 200, 200] and s.in_zone((120, 120, 160, 160), zone)
    assert not s.in_zone((500, 500, 560, 560), zone)
