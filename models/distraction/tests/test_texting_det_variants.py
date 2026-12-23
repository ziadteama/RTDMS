import numpy as np
import texting_det_variants as tdv


def test_frame_scores_zone():
    dets = [((10, 10, 20, 20), 0.9), ((100, 100, 110, 110), 0.3)]
    assert tdv.frame_scores(dets, (0, 0, 50, 50)) == (0.9, 0.3)
    assert tdv.frame_scores([], None) == (0.0, 0.0)


def test_summarise_perfect_separation():
    rows = [dict(dataset="d", variant="v", subject=str(i % 2), label=lab, score=s)
            for i, (lab, s) in enumerate([("held_phone", 0.9), ("held_phone", 0.8),
                                          ("no_phone", 0.1), ("resting_phone", 0.2)])]
    res = tdv.summarise(rows, "v", "d", "score", 0.4)
    assert res["auc"] == 1.0
    assert res["at_threshold"] == {"thr": 0.4, "recall": 1.0, "fpr": 0.0}


def test_read_labels_drops_unclear(tmp_path):
    p = tmp_path / "l.csv"
    p.write_text("id,subject,label\n1,a,held_phone\n2,a,unclear\n3,b,no_phone\n")
    assert [r["id"] for r in tdv.read_labels(p)] == ["1", "3"]


def test_phone_dets_filters():
    class D:
        def __init__(self, cls, conf):
            self.cls, self.conf = cls, conf
            self.box = type("B", (), dict(x1=1, y1=2, x2=3, y2=4))()

    class Det:
        def detect(self, img):
            return [D("phone", 0.5), D("drink", 0.9), D("phone", 0.01)]

    out = tdv.phone_dets(Det(), np.zeros((4, 4, 3), np.uint8), x0=10)
    assert out == [((11, 2, 13, 4), 0.5)]
