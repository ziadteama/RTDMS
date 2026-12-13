"""Confusion matrices for every model.

- 2x2 (actual x predicted) for every row of every table: face (out/face.json), per-alert
  (out/part2_alerts.json), per-image (out/part2_images.json), heart rate (out/physio.json if
  present). Drawn as one PNG per table under figures/.
- 7x7 frame-level confusion of the Action v2 classifier (INT8 NCNN, the Pi's model) on the saved
  crops of SynDD-test, 3MDAD-test and DAD: per-class precision / recall / F1, accuracy, macro-F1
  -> out/action_confusion.json + figures/action_confusion_<set>.png.

python confusion.py   (venv with matplotlib)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

FIG = C.HERE / "figures"
CLASSES = ["normal", "call", "texting", "drinking", "eating", "hand_on_face", "other"]


def action_confusion():
    out = {}
    for ds, split in (("syndd", "test"), ("3mdad", "test"), ("dad", "test")):
        z = np.load(C.CACHE / "crops" / f"{ds}_{split}.npz")
        rows = C.rows_v2(ds, split)
        y = np.array([CLASSES.index(r["cls"]) for r in rows])
        ok = ~np.isnan(z["act"]).any(1)
        p = z["act"][ok].argmax(1)
        y = y[ok]
        cm = np.zeros((7, 7), int)
        for a, b in zip(y, p, strict=True):
            cm[a, b] += 1
        per = {}
        f1s = []
        for i, c in enumerate(CLASSES):
            tp, fp, fn = cm[i, i], cm[:, i].sum() - cm[i, i], cm[i].sum() - cm[i, i]
            if cm[i].sum() == 0:
                continue
            pr = tp / (tp + fp) if tp + fp else 0.0
            rc = tp / (tp + fn) if tp + fn else 0.0
            f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0.0
            f1s.append(f1)
            per[c] = dict(support=int(cm[i].sum()), TP=int(tp), FP=int(fp), FN=int(fn),
                          precision=round(pr, 3), recall=round(rc, 3), F1=round(f1, 3))
        out[f"{ds}_{split}"] = dict(frames=int(len(y)), accuracy=round(float(np.trace(cm) / cm.sum()), 3),
                                    macro_F1=round(float(np.mean(f1s)), 3), classes=CLASSES,
                                    matrix=cm.tolist(), per_class=per)
    return out


def draw_2x2(rows, title, path, label_pos="positive", label_neg="negative"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [r for r in rows if "TP" in r]
    n = len(rows)
    cols = min(4, n)
    rr = (n + cols - 1) // cols
    fig, axes = plt.subplots(rr, cols, figsize=(3.6 * cols, 3.4 * rr), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for ax, r in zip(axes.flat, rows, strict=False):
        m = np.array([[r["TP"], r["FN"]], [r["FP"], r["TN"]]])
        ax.axis("on")
        ax.imshow(m / max(1, m.sum(1, keepdims=True).max()), cmap="Blues", vmin=0, vmax=1)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(m[i, j]), ha="center", va="center", fontsize=13,
                        color="white" if m[i, j] > 0.5 * m.sum(1)[i] and m[i, j] else "black")
        ax.set_xticks([0, 1], [f"pred {label_pos}", f"pred {label_neg}"], fontsize=8)
        ax.set_yticks([0, 1], [f"actual {label_pos}", f"actual {label_neg}"], fontsize=8)
        name = r["model"] + (f" ({r['stage']})" if r.get("stage") else "")
        ax.set_title(f"{name[:46]}\nF1 {r['F1']}  acc {r['accuracy']}", fontsize=8)
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    FIG.mkdir(exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def draw_multi(cm, classes, title, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cm = np.array(cm)
    keep = [i for i in range(len(classes)) if cm[i].sum() or cm[:, i].sum()]
    cm = cm[np.ix_(keep, keep)]
    cls = [classes[i] for i in keep]
    norm = cm / np.maximum(cm.sum(1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)
    for i in range(len(cls)):
        for j in range(len(cls)):
            ax.text(j, i, f"{cm[i, j]}\n{norm[i, j]:.0%}", ha="center", va="center", fontsize=7,
                    color="white" if norm[i, j] > 0.5 else "black")
    ax.set_xticks(range(len(cls)), cls, rotation=40, ha="right", fontsize=8)
    ax.set_yticks(range(len(cls)), cls, fontsize=8)
    ax.set_xlabel("predicted")
    ax.set_ylabel("actual")
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    FIG.mkdir(exist_ok=True)
    fig.savefig(path, dpi=110)
    plt.close(fig)


def slug(s):
    return "".join(c if c.isalnum() else "_" for c in s).strip("_").lower()[:60]


def main():
    act = action_confusion()
    (C.OUT / "action_confusion.json").write_text(json.dumps(act, indent=1))
    for k, v in act.items():
        draw_multi(v["matrix"], v["classes"], f"Action v2 classifier (INT8), frames, {k}: "
                   f"accuracy {v['accuracy']}, macro-F1 {v['macro_F1']}", FIG / f"action_confusion_{k}.png")
    made = []
    face = C.OUT / "face.json"
    if face.exists():
        rows = json.loads(face.read_text())["rows"]
        draw_2x2(rows, "Face: eyes closed on CEW test (1,696 photos)", FIG / "cm_face.png", "closed", "open")
        made.append("cm_face.png")
    p2 = json.loads((C.OUT / "part2_alerts.json").read_text())
    for key, rows in p2["tables"].items():
        f = FIG / f"cm_alert_{slug(key)}.png"
        draw_2x2(rows, f"Per alert (clips): {key}", f)
        made.append(f.name)
    p2i = json.loads((C.OUT / "part2_images.json").read_text())
    for task, rows in p2i["tables"].items():
        f = FIG / f"cm_image_{task}.png"
        draw_2x2(rows, f"Per image: {task} (7,374 SynDD-test frames)", f)
        made.append(f.name)
    ep = C.OUT / "eating_pkg.json"
    if ep.exists():
        e = json.loads(ep.read_text())
        for key, rows in e["tables"].items():
            f = FIG / f"cm_eatpkg_{slug(key.split(' | ')[0])}.png"
            draw_2x2(rows, f"models/eating package, per alert: {key}", f)
            made.append(f.name)
        for m, bysrc in e["frame_confusion_test"].items():
            for src, v in bysrc.items():
                draw_multi(v["matrix"], v["classes"], f"{m}, test frames ({src}): accuracy "
                           f"{v['accuracy']}, macro-F1 {v['macro_F1']}",
                           FIG / f"eatpkg_frames_{slug(m)[:20]}_{src}.png")
    phys = C.OUT / "physio.json"
    if phys.exists():
        rows = json.loads(phys.read_text())["rows"]
        draw_2x2(rows, "Heart rate / HRV fatigue on MPD-DF (60 s windows, LODO)", FIG / "cm_physio.png",
                 "drowsy", "awake")
        made.append("cm_physio.png")
    print({k: (v["accuracy"], v["macro_F1"]) for k, v in act.items()}, len(made), "2x2 figures")


if __name__ == "__main__":
    main()
