import texting_label_syndd_val as v


def test_spread_even_and_bounded():
    assert v.spread(list(range(10)), 2) == [2, 7]
    assert v.spread([1, 2], 5) == [1, 2]


def test_quotas_sum_and_weights():
    q = v.quotas(60)
    assert q == {"P_INT": 24, "OBJ": 18, "REST": 18}


def test_plan_spare_goes_to_rest():
    pool = {"P_INT": [("a", t, "c") for t in range(5)], "OBJ": [("a", t, "c") for t in range(100)],
            "REST": [("a", t, "c") for t in range(100)]}
    picks = v.plan({"d": pool}, 60)
    kinds = [p[1] for p in picks]
    assert len(picks) == 60 and kinds.count("P_INT") == 5 and kinds.count("REST") == 18 + 19


def test_sheet_order_deterministic_and_complete():
    ids = [f"{i:04d}" for i in range(30)]
    a = v.sheet_order(ids)
    assert a == v.sheet_order(ids) and sorted(x for g in a for x in g) == ids
    assert [len(g) for g in a] == [12, 12, 6]
