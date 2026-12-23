import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import texting_label_propose as tl  # noqa: E402
import texting_label_sheets as ts  # noqa: E402

PH = ((1, 2, 3, 4), 0.5)
OB = ((1, 2, 3, 4), 0.4)


def test_label_rule():
    assert tl.propose_label("P_INT", PH, None) == "held_phone"
    assert tl.propose_label("P_INT", None, OB) == "unclear"
    assert tl.propose_label("P_TRANS", PH, None) == "unclear"
    assert tl.propose_label("REST", PH, OB) == "resting_phone"
    assert tl.propose_label("OBJ", None, OB) == "lookalike_held"
    assert tl.propose_label("REST", None, None) == "no_phone"


def test_frame_kind_margin_and_priority():
    spans = [(100, 200, "P_INT", "a"), (150, 250, "OBJ", "b"), (1000, 1100, "REST", "c")]
    assert tl.frame_kind(160, spans)[0] == "P_INT"
    assert tl.frame_kind(240, spans)[0] == "OBJ"
    assert tl.frame_kind(255, spans)[0] is None  # inside phone margin
    assert tl.frame_kind(1050, spans)[0] == "REST"


def test_allocate_fills_quota_from_spare():
    take = tl.allocate({"P_INT": 2, "P_TRANS": 0, "OBJ": 100, "REST": 100}, 20)
    assert sum(take.values()) == 20 and take["P_INT"] == 2 and take["P_TRANS"] == 0
    assert tl.allocate({"REST": 3}, 20)["REST"] == 3


def test_plan_cap_and_balance():
    pools = {str(s): {k: [(f"v{s}", t, "") for t in range(200)] for k in tl.KINDS}
             for s in range(1, 13)}
    picks = tl.plan(pools, 800)
    assert len(picks) <= 800
    per = {s: sum(p[0] == s for p in picks) for s in pools}
    assert max(per.values()) - min(per.values()) <= 1
    assert len({p[:4] for p in picks}) == len(picks)  # no duplicate frames


def test_manifest_columns_and_sheet(tmp_path):
    assert tl.COLUMNS[:4] == ["id", "subject", "video", "t"]
    for c in ("interval_label", "phone_box", "proposed_label", "crop_path"):
        assert c in tl.COLUMNS
    with (tmp_path / "m.csv").open("w", newline="") as f:
        csv.DictWriter(f, tl.COLUMNS).writeheader()
    tiles = [(f"{i:04d}", np.zeros((220, 300, 3), np.uint8)) for i in range(20)]
    sheet = ts.make_sheet(tiles)
    assert sheet.shape[1] <= 1000 and sheet.shape[0] <= 900
    assert [len(c) for c in ts.chunks(list(range(25)))] == [12, 12, 1]
