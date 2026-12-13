"""out/*.json -> results.md + results.json.

Layout follows what the supervisor asked for (voice note, 9 Dec 2026): for EACH model, how it was
trained, the dataset, and its accuracy BEFORE and AFTER training on the agreed metrics, then the
result. Every measured number is read from out/*.json (written by the scoring scripts); the only
typed-in numbers are training facts quoted from the repo docs (cited per model) and the clearly
marked earlier-report figures for the two parts whose test data is not on this PC.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

# model names exactly as score_part2.py writes them
NEVER = "never alert"
V2D = "det_v2d (release rules)"
V2H = "det_v2h (fisheye fine-tune, release rules)"
COCO = "stock YOLO26n COCO (release rules)"
SF = "State Farm classifier (models/phone ONNX)"
AP = "Action v2 hybrid as on the Pi (stream.py --hybrid: calls only), crops 2.5 fps"
AT = "Action v2 + lap texting check (Task 6 v3 config), crops 2.5 fps"
AL = "Action v2 hybrid as on the Pi, live 10 fps frames (SynDD only)"
IR4 = "IR-4 cup model (hand at mouth + cup, phone veto)"
HF = "held_food3 (stream.py --held, live HeldLive)"
GRU = "Eating GRU (IR head, phone veto + no eating while drinking)"
TB = "Temporal model B (experiments/temporal_model.py, det_v2d features)"
HFF = "held_food3 food class (same gate, 3 of 5 rule)"
SYN, FULL, IRS = "SynDD test (276 clips)", "SynDD + 3MDAD + DAD (540 clips)", "SynDD + DAD, IR (315 clips)"

TARGET = dict(recall=0.85, F1=0.85, fa_h=5.0)

EATPKG_DOC = ("models/eating on branch phone/eating-mnv3: `docs/EVIDENCE.md`, run folders "
              "`models/eating/runs/mnv3_*` (untracked in the main checkout)")


def opt(name):
    p = C.OUT / name
    return json.loads(p.read_text()) if p.exists() else None


def load():
    p2 = json.loads((C.OUT / "part2_alerts.json").read_text())
    p2i = json.loads((C.OUT / "part2_images.json").read_text())
    bench = json.loads((C.OUT / "bench.json").read_text())
    return p2, p2i, bench


def row(p2, beh, set_name, model):
    for r in p2["tables"].get(f"{beh} | {set_name}", []):
        if r["model"] == model:
            return r
    raise KeyError((beh, set_name, model))


def irow(p2i, task, model):
    return next(r for r in p2i["tables"][task] if r["model"] == model)


def f(v):
    return "-" if v is None else str(v)


def meets(r):
    if "TP" not in r:
        return "-"
    ok = (r["recall"] or 0) >= TARGET["recall"] and (r["F1"] or 0) >= TARGET["F1"] and \
        (r.get("false_alarms_per_h") or 0) <= TARGET["fa_h"]
    return "yes" if ok else "no"


def ba_table(lines):
    """lines: [(role, test label, row dict)] -> markdown before/after table (per alert)."""
    head = ["", "Test", "Model", "TP", "FP", "FN", "TN", "Accuracy", "Precision", "Recall", "F1",
            "False alarms", "False alarms / h", "Meets target"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for role, test, r in lines:
        if "TP" not in r:
            out.append(f"| {role} | {test} | {r['model']} | NOT FOUND: {r['why']} |" + " |" * 10)
            continue
        out.append("| " + " | ".join([role, test, r["model"], f(r["TP"]), f(r["FP"]), f(r["FN"]),
                                       f(r["TN"]), f(r["accuracy"]), f(r["precision"]),
                                       f(r["recall"]), f(r["F1"]), f(r["false_alarms"]),
                                       f(r["false_alarms_per_h"]), meets(r)]) + " |")
    return "\n".join(out)


def bai_table(lines):
    head = ["", "Task", "Model", "Images", "TP", "FP", "FN", "TN", "Accuracy", "Precision", "Recall",
            "F1", "Threshold (from SynDD-val)"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for role, task, r in lines:
        out.append("| " + " | ".join([role, task, r["model"], f(r["images"]), f(r["TP"]), f(r["FP"]),
                                       f(r["FN"]), f(r["TN"]), f(r["accuracy"]), f(r["precision"]),
                                       f(r["recall"]), f(r["F1"]), f(r["threshold"])]) + " |")
    return "\n".join(out)


COLS = ["TP", "FP", "FN", "TN", "accuracy", "precision", "recall", "F1"]


def full_table(rows, lat, per_image=False):
    head = ["Model"] + COLS + (["false alarms (FP images)"] if per_image else
                               ["false alarms", "false alarms / h"]) + ["threshold (source)", "PC latency"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        if "TP" not in r:
            out.append(f"| {r['model']} | NOT FOUND: {r['why']} |" + " |" * (len(head) - 2))
            continue
        vals = [f(r[c]) for c in COLS]
        vals += [f(r["false_alarms"])] if per_image else [f(r["false_alarms"]), f(r["false_alarms_per_h"])]
        out.append(f"| {r['model']} | " + " | ".join(vals) +
                   f" | {r['threshold']} ({r['threshold_source']}) | {lat.get(r['model'], '')} |")
    return "\n".join(out)


def latency(bench):
    ms, fp, cp = bench["ms"], bench["frame_pass_ms_per_frame_mean"], bench["crops_pass_ms_per_crop_mean"]
    ear = round((cp["ear_r"] + cp["ear_l"]) / 2, 2)
    return {
        NEVER: "-",
        V2D: f"{ms['det_v2d NCNN FP32 @512']} ms/frame",
        V2H: f"{ms['det_v2h NCNN FP32 @512']} ms/frame",
        COCO: f"{ms['stock YOLO26n COCO NCNN @416']} ms/frame",
        SF: f"{fp['sf']} ms/frame",
        AP: f"{cp['action']} ms/crop + {ear} ms per ear crop",
        AT: f"{cp['action']} + 2 x {ear} + {cp['lap']} ms/sample",
        AL: f"{fp['hybrid']} ms/frame",
        IR4: f"{ms['IR-4 cup model ONNX (128 crop)']} ms/crop (hand at mouth only) + pose",
        HF: f"{fp['held']} ms/frame (pose + crop, mean)",
        GRU: f"{ms['eating GRU backbone ONNX (128 crop)']} ms/crop + GRU head",
        TB: f"{ms['det_v2d NCNN FP32 @512']} ms/frame (det_v2d) + tiny 1D conv",
        HFF: f"{fp['held']} ms/frame (shared with drinking)",
        "det_v2d": f"{ms['det_v2d NCNN FP32 @512']} ms/frame",
        "det_v2h": f"{ms['det_v2h NCNN FP32 @512']} ms/frame",
        "coco": f"{ms['stock YOLO26n COCO NCNN @416']} ms/frame",
        "state_farm": f"{fp['sf']} ms/frame",
        "action_v2": f"{cp['action']} ms/crop",
        "ear_check": f"{ear} ms/crop",
        "lap_check": f"{cp['lap']} ms/crop",
        "held_food3": f"{ms['held_food3 ONNX (128 crop)']} ms/crop",
        "ir4": f"{ms['IR-4 cup model ONNX (128 crop)']} ms/crop",
    }


def model_sections(p2, p2i):
    R = lambda beh, s, m: row(p2, beh, s, m)  # noqa: E731
    I = lambda t, m: irow(p2i, t, m)  # noqa: E731
    S = []

    def sec(title, what, data, training, lines, img_lines, result):
        S.extend([f"### {title}", "", f"**What it is.** {what}", "", f"**Dataset.** {data}", "",
                  f"**How it was trained.** {training}", "",
                  "**Before vs after (same frozen test, same counting rule):**", "", ba_table(lines), ""])
        if img_lines:
            S.extend(["Per image (one frozen set of SynDD-test frames, see 2B below):", "",
                      bai_table(img_lines), ""])
        S.extend([f"**Result.** {result}", ""])

    v2d_p, coco_p = R("phone use", SYN, V2D), R("phone use", SYN, COCO)
    sec("2.1 Phone / drink / food detector: det_v2d (YOLO26n)",
        "One small detector (2.5 M parameters) that boxes phone, drink and food in the gray (IR) "
        "driver view; the release rules turn boxes into alerts (phone box in >= 60 % of the last "
        "1 s; drink / food box over the lower face).",
        "53,889 training / 6,557 validation / 4,780 test images: SynDD mirror-view video (69 "
        "drivers split 49 / 10 / 10 by driver), Open Images V7, Roboflow DMS_Project v2 and "
        "ADMS_FINAL_3 v1, EBDD, plus 7,010 gray copies and 7,913 copies with a real hand pasted "
        "over the phone. Boxes from a teacher (YOLO26m at 1280 px; YOLO-World for food), kept only "
        "when they match the action label. (`models/README.md`, `docs/DETECTOR_V2.md`, `docs/DATA.md`)",
        "Start from the COCO-pretrained YOLO26n -> 7 epochs on Open Images + SynDD + EBDD (416 px) "
        "-> 35 epochs on the full mix (det_v2b, 416 px) -> 15 epochs gray-only at 512 px, lr 0.002 "
        "(det_v2d). Augmentation: mosaic, flip, zoom +-50 %, shift +-10 %, rotate +-5 deg, "
        "brightness +-40 %. Thresholds (phone 0.40, drink 0.45, food 0.40) chosen on the 10 "
        "validation drivers.",
        [("before", "phone use, SynDD 276", coco_p), ("after", "phone use, SynDD 276", v2d_p),
         ("before", "calls, SynDD", R("calls only", SYN, COCO)), ("after", "calls, SynDD", R("calls only", SYN, V2D)),
         ("before", "texting, SynDD", R("texting only", SYN, COCO)), ("after", "texting, SynDD", R("texting only", SYN, V2D)),
         ("before", "drinking, SynDD 276", R("drinking", SYN, COCO)), ("after", "drinking, SynDD 276", R("drinking", SYN, V2D)),
         ("before", "eating, SynDD 276", R("eating", SYN, COCO)), ("after", "eating, SynDD 276", R("eating", SYN, V2D)),
         ("after", "phone use, 540 clips", R("phone use", FULL, V2D)),
         ("after", "drinking, IR 315 clips", R("drinking", IRS, V2D))],
        [("before", "phone", I("phone", "coco")), ("after", "phone", I("phone", "det_v2d")),
         ("before", "drink", I("drink", "coco")), ("after", "drink", I("drink", "det_v2d"))],
        f"Training lifted phone-use F1 on SynDD from {coco_p['F1']} (stock COCO model) to "
        f"{v2d_p['F1']}, with {v2d_p['false_alarms_per_h']} false alarms / h, and drinking from "
        f"{R('drinking', SYN, COCO)['F1']} to {R('drinking', SYN, V2D)['F1']}. Texting stays low "
        f"(recall {R('texting only', SYN, V2D)['recall']}: the hand hides the phone) and eating is "
        f"0 (food is almost never visible from the mirror). On real IR (DAD) it reads the steering "
        f"wheel as a phone: {R('phone use', FULL, V2D)['false_alarms_per_h']} false alarms / h over "
        "all 540 clips. That is why it was replaced on the Pi.")

    sec("2.2 Fisheye fine-tune: det_v2h",
        "det_v2d fine-tuned for the Pi's 160 deg lens.",
        "det_v2d's training set + 6,718 SynDD frames projected onto a simulated 1296x972 fisheye "
        "sensor (the Pi OV5647 mode) and cut with the live DriverROI. (`docs/OVERNIGHT_REPORT.md`, "
        "Addition 3)",
        "8 epochs from det_v2d. Thresholds phone 0.35, drink 0.55 chosen on validation; food "
        "threshold picked here on SynDD-val (the model card gives none).",
        [("before", "phone use, SynDD 276", v2d_p), ("after", "phone use, SynDD 276", R("phone use", SYN, V2H)),
         ("before", "drinking, SynDD 276", R("drinking", SYN, V2D)), ("after", "drinking, SynDD 276", R("drinking", SYN, V2H))],
        [("before", "phone", I("phone", "det_v2d")), ("after", "phone", I("phone", "det_v2h")),
         ("before", "drink", I("drink", "det_v2d")), ("after", "drink", I("drink", "det_v2h"))],
        f"On the normal (non-fisheye) SynDD view it is about the same as det_v2d (phone-use F1 "
        f"{R('phone use', SYN, V2H)['F1']} vs {v2d_p['F1']}) but adds false alarms "
        f"({R('phone use', SYN, V2H)['false_alarms_per_h']} / h vs {v2d_p['false_alarms_per_h']}). "
        "Its gain is meant for the real fisheye lens, which has no labelled test data yet. "
        "3MDAD / DAD: not scorable (frames gone).")

    at, ap = R("phone use", FULL, AT), R("phone use", FULL, AP)
    v2d_full = R("phone use", FULL, V2D)
    sec("2.3 Phone calls and texting: Action v2 (action classifier + ear / lap phone checks)",
        "Three small classifiers on crops around the face mesh: an action classifier (YOLO26n-cls, "
        "224 px upper-body crop, 7 classes) + an ear phone check (128 px, both ears) + a lap phone "
        "check (128 px under the chin). CALL = action 'call' >= 70 % of 2 s with ear phone > 0.5 "
        "(or the ear check alone >= 70 %); TEXTING = 'texting' >= 70 % of 1.5 s with lap phone > "
        "0.4. All three run as INT8 NCNN on the Pi. **The Pi stream (`stream.py --hybrid`) runs "
        "calls only**; texting was handed to the face model's head-down rule.",
        "Crops at 2.5 fps: SynDD mirror view 49 / 10 / 10 drivers (52,125 frames), det_v2 SynDD "
        "fisheye (6,188), 3MDAD front gray 35 train / 15 test drivers (60,655), EBDD gray (5,972), "
        "balanced to 62,085 training crops; ear check on 9,626 phone crops (Open Images, "
        "DMS_Project v2, ADMS_FINAL_3, det_v2 phone boxes) + empty-hand crops. DAD is test only. "
        "(`action_v1/REPORT.md`, `REPORT_v2.md`)",
        "YOLO26n-cls from ImageNet weights; the action model peaks at epoch 5 (val top-1 0.655). "
        "The lap check was fine-tuned from the ear model on lap crops (val AUC 0.49 -> 0.84). "
        "INT8 (KL) NCNN export. Thresholds (ear 0.5, lap 0.4, 70 % windows) chosen on SynDD-val. "
        "**Before** = det_v2d, the phone model it replaced (the ImageNet starting weights have no "
        "driver classes, so they have no 'before' score).",
        [("before", "phone use, 540 clips", v2d_full), ("after", "phone use, 540 clips (Task 6 config)", at),
         ("after", "phone use, 540 clips (as on Pi)", ap),
         ("before", "calls, 540 clips", R("calls only", FULL, V2D)), ("after", "calls, 540 clips (Task 6 config)", R("calls only", FULL, AT)),
         ("after", "calls, 540 clips (as on Pi)", R("calls only", FULL, AP)),
         ("before", "texting, 540 clips", R("texting only", FULL, V2D)), ("after", "texting, 540 clips (Task 6 config)", R("texting only", FULL, AT)),
         ("before", "phone use, SynDD 276", v2d_p), ("after", "phone use, SynDD 276 (Task 6 config)", R("phone use", SYN, AT)),
         ("after", "calls, SynDD live 10 fps (as on Pi)", R("calls only", SYN, AL))],
        [("before", "phone", I("phone", "det_v2d")), ("after", "phone", I("phone", "action_v2")),
         ("after", "phone (ear check)", I("phone", "ear_check")), ("after", "phone (lap check)", I("phone", "lap_check"))],
        f"Over all 540 clips, phone-use F1 rose from {v2d_full['F1']} (det_v2d) to {at['F1']} and "
        f"false alarms fell from {v2d_full['false_alarms_per_h']} to {at['false_alarms_per_h']} / h. "
        f"Calls: recall {R('calls only', FULL, AT)['recall']}, F1 {R('calls only', FULL, AT)['F1']} "
        f"(meets the target). Texting: F1 {R('texting only', FULL, AT)['F1']} (does not). As run on "
        f"the Pi (calls only), phone-use recall is {ap['recall']} because texting is not alerted "
        "there by design.")

    ir4_full, v2d_dr_full = R("drinking", IRS, IR4), R("drinking", IRS, V2D)
    sec("2.4 Drinking: IR-4 cup model (hand at the mouth + cup)",
        "A pose / face-mesh gate finds the hand at the mouth; a 128 px gray crop there goes to a "
        "YOLO26n-cls cup / empty-hand classifier; a short-window rule with a phone veto raises "
        "DRINKING.",
        "22,612 hand-at-mouth crops (gate h 0.35, K 1.25) from the training drivers of 3MDAD, "
        "SynDD and EBDD only (no test drivers), + 1,500 phone-at-mouth hard negatives. IR test: "
        "SynDD-test 10 drivers + DAD 3 drivers (true IR). (`action_v1/HELD_OBJECT.md`, `ir_report.md`)",
        "YOLO26n-cls 128 px, distilled from a larger 's' control; IR-3 = + 1,500 phone hard "
        "negatives; IR-4 = + light camera simulation (p 0.3). Rule params p 0.5, x 10, window "
        "0.3 s picked on SynDD-val. **Before** = det_v2d's drinking rule.",
        [("before", "drinking, IR 315 clips", v2d_dr_full), ("after", "drinking, IR 315 clips", ir4_full),
         ("before", "drinking, SynDD 276", R("drinking", SYN, V2D)), ("after", "drinking, SynDD 276", R("drinking", SYN, IR4))],
        [("before", "drink", I("drink", "det_v2d")), ("after", "drink", I("drink", "ir4"))],
        f"Same recall as det_v2d on the IR set ({ir4_full['recall']}) with fewer false alarms "
        f"({v2d_dr_full['false_alarms_per_h']} -> {ir4_full['false_alarms_per_h']} / h), F1 "
        f"{v2d_dr_full['F1']} -> {ir4_full['F1']}. Meets target on the IR set: {meets(ir4_full)}.")

    hf = R("drinking", SYN, HF)
    sec("2.5 Drinking as the Pi runs it today: held_food3",
        "The Pi's `stream.py --held` path: the same hand-at-mouth gate and crop (pose every "
        "0.15 s), classifier `held_food3.onnx` (cup_bottle / empty_hand / food), DRINKING when >= 3 "
        "of the last 5 samples have P(cup) + P(food) >= 0.5, phone veto from the hybrid.",
        "`held_food3.onnx` is byte-identical to `action_v1/_held_data/food/food3_coco/weights/"
        "best.onnx`. **Its training data and settings were not saved in the repo** (only the "
        "weights), so they cannot be reported here.",
        "Unknown (see dataset). Its threshold 0.5 comes from `held_params.json`, which was picked "
        "on SynDD-val for IR-4, not for this model. It was never scored before this run.",
        [("before", "drinking, SynDD 276", R("drinking", SYN, V2D)), ("after", "drinking, SynDD 276", hf),
         ("compare", "drinking, SynDD 276", R("drinking", SYN, IR4))],
        [("after", "drink", I("drink", "held_food3")), ("compare", "drink", I("drink", "ir4"))],
        f"Recall {hf['recall']} but {hf['false_alarms_per_h']} false alarms / h on SynDD (F1 "
        f"{hf['F1']}), against IR-4's {R('drinking', SYN, IR4)['false_alarms_per_h']} / h (F1 "
        f"{R('drinking', SYN, IR4)['F1']}) on the same clips. **The model the Pi runs today is "
        "clearly worse than IR-4.** DAD: not scorable (frames gone).")

    gru = R("eating", SYN, GRU)
    sec("2.6 Eating: GRU over hand-at-mouth crops",
        "A small GRU over the last 7 hand-at-mouth samples (~2 s) of IR-3 backbone features + cup "
        "probability; runs only when the hand is at the mouth; phone veto; no eating while the "
        "drinking alert is on.",
        "SynDD mirror-view sequences of the 49 training drivers + phone hard-negative windows; "
        "validation SynDD-val; test SynDD-test (19 eating clips). No true-IR eating data exists on "
        "disk. (`action_v1/ir_report.md`, `ir_eat_train.py`)",
        "GRU (64 units), 25 epochs, class-weighted; event rule mean P(eating) over 5 samples > "
        "0.98, 30 s refractory, picked on SynDD-val. **Before** = det_v2d's food rule.",
        [("before", "eating, SynDD 276", R("eating", SYN, V2D)), ("after", "eating, SynDD 276", gru),
         ("compare", "eating, SynDD 276", R("eating", SYN, HFF))],
        [],
        f"Eating went from {R('eating', SYN, V2D)['TP']} / 19 to {gru['TP']} / 19 caught (F1 "
        f"{gru['F1']}) at {gru['false_alarms_per_h']} false alarms / h, mostly yawning "
        f"(" + ", ".join(f"{k} {v}" for k, v in gru['false_alarms_by_label'].items()) + "). Does not meet the target; experimental.")

    tb = TB
    sec("2.7 Temporal model B (experiments/temporal_model.py)",
        "A causal 1-D conv network (~3 s field) on 20 per-frame features from the face mesh and "
        "det_v2d boxes; one score each for phone, drinking, eating.",
        "SynDD training drivers (the same det_v2d inputs, 10 fps); thresholds on SynDD-val.",
        "40 epochs AdamW lr 3e-3; thresholds saved with the model: phone 0.99, drink 0.98, eat "
        "0.99. **Before** = det_v2d's hand-written rules on the same inputs.",
        [("before", "phone use, SynDD 276", v2d_p), ("after", "phone use, SynDD 276", R("phone use", SYN, tb)),
         ("before", "drinking, SynDD 276", R("drinking", SYN, V2D)), ("after", "drinking, SynDD 276", R("drinking", SYN, tb)),
         ("before", "eating, SynDD 276", R("eating", SYN, V2D)), ("after", "eating, SynDD 276", R("eating", SYN, tb))],
        [],
        f"Better than the rules for drinking (F1 {R('drinking', SYN, V2D)['F1']} -> "
        f"{R('drinking', SYN, tb)['F1']}), worse for phones ({v2d_p['F1']} -> "
        f"{R('phone use', SYN, tb)['F1']}), no eating caught. Not used.")

    sf = R("phone use", SYN, SF)
    sec("2.8 Ready-made State Farm classifier (models/phone)",
        "An off-the-shelf YOLOv8n-cls (Safe-Drive-TN weights, State Farm c0..c9 collapsed to "
        "phone / eating / safe) on the whole frame.",
        "State Farm: colour photos from the passenger side. None of our data.",
        "Not trained by us, so it has only a 'before' row. Its phone threshold was picked on "
        "SynDD-val.",
        [("before", "phone use, SynDD 276", sf)],
        [("before", "phone", I("phone", "state_farm"))],
        "On the gray mirror view it outputs about the same phone probability (~0.35) on every "
        "frame, so no threshold separates phone from normal driving. SynDD-val search "
        "(threshold, recall, false alarms / h): "
        + "; ".join(f"{t[0]}: {t[1]}, {t[2]}" for t in p2["val_threshold_search"]["state_farm"]["phone"][:3])
        + f". Picked {sf['threshold']}: no alerts on test. Dropped.")
    return S


def cm_table(rows, extra):
    """Generic before/after table with the confusion counts; extra = [(header, key)]."""
    head = ["Model", "Stage", "TP", "FP", "FN", "TN", "Accuracy", "Precision", "Recall", "F1"] + \
        [h for h, _ in extra] + ["Threshold (source)"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        out.append("| " + " | ".join([r["model"], r.get("stage", ""), f(r["TP"]), f(r["FP"]), f(r["FN"]),
                                       f(r["TN"]), f(r["accuracy"]), f(r["precision"]), f(r["recall"]),
                                       f(r["F1"])] + [f(r.get(k)) for _, k in extra]
                                      + [f"{r['threshold']} ({r['threshold_source']})"]) + " |")
    return "\n".join(out)


def multi_table(v):
    """3x3 / 7x7 confusion as a markdown table (rows = actual, columns = predicted) + per class."""
    cls = v["classes"]
    keep = [i for i in range(len(cls)) if sum(v["matrix"][i]) or sum(r[i] for r in v["matrix"])]
    out = ["| actual (rows) vs predicted (columns) | " + " | ".join(cls[i] for i in keep) + " |",
           "|" + "---|" * (len(keep) + 1)]
    for i in keep:
        out.append(f"| **{cls[i]}** | " + " | ".join(str(v["matrix"][i][j]) for j in keep) + " |")
    out += ["", "| Class | Support | TP | FP | FN | Precision | Recall | F1 |", "|---|---|---|---|---|---|---|---|"]
    for c, q in v["per_class"].items():
        out.append(f"| {c} | {q['support']} | {q['TP']} | {q['FP']} | {q['FN']} | {q['precision']} | "
                   f"{q['recall']} | {q['F1']} |")
    return "\n".join(out)


def face_section(face):
    md = ["## Part 1: Face model (MediaPipe face mesh + EAR / PERCLOS)", "",
          "**What it is.** One pretrained MediaPipe face landmarker (478 points); eye closure from the "
          "eye aspect ratio (EAR = eye height / eye width from 6 points per eye, mean of both eyes), "
          "then blink / PERCLOS / microsleep timing; head pose and gaze by geometry.", "",
          "**How it was trained.** The network is **not** trained by us: it is Google's face "
          "landmarker as shipped. What we tune is the eye-closed threshold. **Before** = the face "
          "package's default profile (EAR open 0.30, closed 0.10, closed below openness 0.20, so EAR "
          "< 0.14). **After** = threshold calibrated on the 727 tuning photos (best F1). The live "
          "system calibrates per driver (2 s eyes open + 2 s closed) instead.", ""]
    if not face:
        return md + ["**Fair test: NOT FOUND** (CEW not on disk; checked D:/rtdms-data/cew).", ""]
    sp = face["split"]
    md += [f"**Dataset.** CEW, Closed Eyes in the Wild (Song et al. 2014): 2,423 faces, 1,192 eyes "
           "closed (from the Internet) and 1,231 open (from LFW), the 100x100 face version, "
           "downloaded again on 13 Dec 2026 from the dataset's official page (the Task 6 copy was "
           "lost in the PC reset). Split rebuilt with the **same sizes as Task 6**, stratified, seed "
           f"0: tuning {sp['tuning']} ({sp['tuning_closed']} closed), test {sp['test']} "
           f"({sp['test_closed']} closed). Same sizes, not necessarily the same photos. Each face is "
           "padded 50 px and resized to 400x400 so the detector sees a margin. Positive = eyes closed. "
           f"Mean EAR on test: closed {face['ear_test_mean']['closed']}, open {face['ear_test_mean']['open']}.",
           "", "**Before vs after (one frozen test, 1,696 photos):**", "",
           cm_table(face["rows"], [("False-alarm rate (FP / open eyes)", "false_alarm_rate"),
                                   ("No face found", "detection_failures"), ("PC ms / image", "latency_ms")]),
           "", "![Face confusion matrices](figures/cm_face.png)", ""]
    R = {(r["model"], r["stage"]): r for r in face["rows"]}
    b, a = R[("MediaPipe + EAR", "before calibration")], R[("MediaPipe + EAR", "after calibration")]
    hb = [r for r in face["rows"] if r["model"].startswith("Haar")]
    md += [f"**Result.** MediaPipe + EAR: F1 {b['F1']} before -> {a['F1']} after calibration "
           f"(recall {b['recall']} -> {a['recall']}, accuracy {b['accuracy']} -> {a['accuracy']}): the "
           "default threshold is already close, calibration trades a few false alarms for more "
           "closed eyes caught. Meets the >= 85 % accuracy target. The landmarker's own eyeBlink "
           "score is about as good once tuned. The classic Haar eye cascade (OpenCV) is far behind "
           f"(F1 {hb[-1]['F1']} even tuned): it often finds an 'eye' in a closed eye too. The earlier "
           "Task 6 figures (MediaPipe + EAR F1 0.945, Haar 0.817) were on the lost split; the YuNet + "
           "MRL CNN eye model weights are not on disk (NOT FOUND), so that row is not re-measured.", ""]
    return md


def physio_section(ph, bm):
    md = ["## Part 3: Heart rate / HRV (models/physiology)", "",
          "**What it is.** Beat intervals (wrist PPG or the Garmin watch) -> 60 s window -> heart "
          "rate + 7 HRV features -> a logistic-regression fatigue score. Live role: vital signs and a "
          "quality gate; the fatigue score is **shadow only** (logged, weight 0 in fusion).", "",
          "### 3.1 Heart-rate accuracy (signal processing, no training)", ""]
    if bm:
        md += [f"**Dataset.** PhysioNet BIDMC PPG and Respiration (53 ICU patients, 8 min each, finger "
               f"PPG 125 Hz, reference HR from the ECG monitor), downloaded 13 Dec 2026. Records on "
               f"disk: {bm['records_on_disk']}, scored: {bm['records_scored']}. The Pi service "
               "(`dms_physiology`, read-only) is replayed on every record exactly like "
               "`tools/validate_bidmc.py` (which the repo had run on record 01 only).", "",
               "| Records | HR outputs | Withheld by the quality gate | MAE (bpm) | Median error | p95 error | "
               "Outputs <= 3 bpm (pass) | Outputs > 3 bpm (fail) | Records with MAE <= 3 |",
               "|---|---|---|---|---|---|---|---|---|",
               f"| {bm['records_scored']} | {bm['outputs']} | {bm['withheld']} | {bm['mae_bpm']} | "
               f"{bm['median_abs_err_bpm']} | {bm['p95_bpm']} | {bm['within_3_bpm']} "
               f"({bm['share_within_3_bpm']:.1%}) | {bm['over_3_bpm']} | {bm['records_mae_le_3']} / "
               f"{bm['records_scored']} |", "",
               f"Record 01 (the repo's regression check): MAE {bm['record_01'][0]['mae_bpm']} bpm "
               "(the repo records 0.508; reproduced). Target <= 3 bpm.", "",
               "| Record | Outputs | Withheld | MAE | p95 | <= 3 bpm | > 3 bpm |", "|---|---|---|---|---|---|---|"]
        md += [f"| {r['record']:02d} | {r.get('outputs')} | {r.get('withheld')} | {r.get('mae_bpm')} | "
               f"{r.get('p95_bpm')} | {r.get('within_3_bpm')} | {r.get('over_3_bpm')} |" for r in bm["per_record"]]
        md += [""]
    else:
        md += ["**NOT FOUND**: BIDMC not on disk (checked D:/rtdms-data/bidmc).", ""]
    md += ["### 3.2 Drowsiness from heart rate / HRV (MPD-DF)", ""]
    if not ph:
        return md + ["**NOT FOUND**: MPD-DF not on disk (checked D:/rtdms-data/mpddf).", ""]
    md += [f"**Dataset.** MPD-DF (figshare 10.6084/m9.figshare.28455737, CC BY 4.0): 50 sleep-deprived "
           "drivers, 2 h simulated drive, ECG + physician EEG ratings (0 awake, 1 fatigue, 2 drowsy, "
           f"3-4 sleep). Downloaded 13 Dec 2026; windows built with the repo's `tools/mpddf_pilot.py` "
           f"through the Pi's RrHrv code: 50 drivers downloaded, {ph['drivers_in_data']} give windows "
           "(driver 42 has none, as in the repo's own run: 66,454 windows, same count), "
           f"{ph['drivers_scored']} scored after the protocol, "
           f"{ph['windows']} windows of 60 s every 5 s ({ph['hours']} h), {ph['positives']} "
           "drowsy. Protocol of `tools/mpddf_score.py`: first 5 min = personal baseline (dropped), "
           "window purity >= 80 %, awake (0) vs drowsy (>= 2), label 1 dropped.", "",
           "**How it was trained.** Leave-one-driver-out: every row is trained on the other drivers "
           "and tested on the held-out one, so every window is a test window exactly once. **Before** "
           "= the WESAD stress model the project started with (`fatigue_wesad_v1.json`, as shipped, "
           "threshold 0.5). **After** = the shipped HR shadow model `hr_shadow_mpddf_v1` (HR change "
           "from baseline + 10-min HR trend). Threshold 0.7 for every learned row (the shipped one). "
           "False alarm = an alert that starts in an awake window.", "",
           cm_table(ph["rows"], [("False-alarm rate (FP / awake windows)", "false_alarm_rate"),
                                 ("False alarms / h", "false_alarms_per_h"),
                                 ("Per-driver AUROC (mean)", "per_driver_auroc_mean")]),
           "", "![Heart-rate confusion matrices](figures/cm_physio.png)", ""]
    R = {r["model"]: r for r in ph["rows"]}
    w = next(r for r in ph["rows"] if r["model"].startswith("WESAD"))
    hr = next(r for r in ph["rows"] if r["model"].startswith("HR only"))
    t = next(r for r in ph["rows"] if r["model"].startswith("drive time"))
    md += [f"**Result.** Before (WESAD model): F1 {w['F1']}, per-driver AUROC {w['per_driver_auroc_mean']}. "
           f"After (HR shadow): F1 {hr['F1']}, recall {hr['recall']}, AUROC {hr['per_driver_auroc_mean']} "
           "(TP / FP / FN / TN identical to the validation stored in the shipped "
           "`hr_shadow_mpddf_v1.json`, so the re-run reproduces it exactly). "
           f"But the clock alone (drive time) gets F1 {t['F1']}, AUROC {t['per_driver_auroc_mean']}: in "
           "this lab protocol drowsiness rises with time, and heart rate adds little beyond it. No row "
           "meets F1 >= 0.85; drowsy windows are rare, so precision stays low. This is why heart rate "
           "is a vital sign + quality gate in the product and the fatigue score stays shadow only.", ""]
    return md


def eatpkg_section(e):
    if not e:
        return []
    T = e["tables"]
    md = ["### 2.9 Eating / drinking package: models/eating (MobileNetV3 frame classifier)", "",
          "**What it is.** A separate eating / drinking model: MobileNetV3 on a 224 px gray crop of the "
          "driver's face area, 3 classes (NORMAL / EATING / DRINKING), then a timing filter (EMA 0.3 s, "
          "enter threshold, >= 0.4 s on). Eating is **disabled** in its product config.", "",
          f"**Dataset.** v1/v2: SynDD mirror view (train 70,723 normal / 6,335 eating / 2,158 drinking "
          "frames); v3: + EatSense (meal videos, red-weighted gray as a near-IR stand-in); v6: + "
          "Drive&Act inner-mirror NIR clips with 2 held-out drivers for validation. Test: SynDD 10 "
          f"test drivers, DAD true IR 3 drivers, EatSense test, Drive&Act mirror test. ({EATPKG_DOC})", "",
          "**How it was trained.** ImageNet-pretrained MobileNetV3, fine-tuned per version; v2 adds a "
          "GRU over frame features (out-of-fold); v4 / v5 were rejected on test. Thresholds frozen on "
          "validation: v2/v3 drinking 0.6, eating 0.7; v6 drinking 0.7, eating 0.9. **Before** = v2 "
          "(first full model with the GRU), **after** = v3 (product) and v6.", "",
          "**Same 276 SynDD-test clips and counting rule as Part 2** (its saved per-frame test "
          "outputs, through its own timing filter; DAD clips cannot be mapped to its stream windows):", "",
          "Drinking:", "", full_table(T["drinking | SynDD test (276 clips)"], {}), "",
          "Eating (diagnostic: eating is off in the product):", "",
          full_table(T["eating | SynDD test (276 clips)"], {}), "",
          "**Frame level, no filter (3x3 confusion on the labelled test frames each run saved):**", ""]
    for m, bysrc in e["frame_confusion_test"].items():
        for src, v in bysrc.items():
            md += [f"*{m}, {src}: {v['frames']} frames, accuracy {v['accuracy']}, macro-F1 {v['macro_F1']}*", "",
                   multi_table(v), ""]
    d = {r["model"]: r for r in T["drinking | SynDD test (276 clips)"]}
    v2 = next(r for k, r in d.items() if "v2" in k)
    v3 = next(r for k, r in d.items() if "v3" in k)
    md += [f"**Result.** Drinking on SynDD: F1 {v2['F1']} (v2) -> {v3['F1']} (v3), false alarms "
           f"{v2['false_alarms_per_h']} -> {v3['false_alarms_per_h']} / h; recall {v3['recall']}, below "
           "the 0.85 target and below IR-4 on the same clips. Eating stays unusable in a car (every "
           "version). Its own report: v3 drinking 17/20 SynDD + 2/2 DAD with its own event counting "
           "(not comparable to the clip rule here). Not on the Pi.", ""]
    return md


def confusion_section(act):
    md = ["## Confusion matrices", "",
          "Every 2x2 table above already lists TP / FP / FN / TN (= the confusion matrix: rows actual "
          "positive / negative, columns alert / no alert). The same numbers as pictures, one panel per "
          "model:", ""]
    for fig in sorted((C.HERE / "figures").glob("cm_*.png")):
        md.append(f"- [{fig.stem}](figures/{fig.name})")
    md += ["", "### Action v2 classifier, every class (frames, argmax, INT8 model as on the Pi)", "",
           "7 classes, rows = true class of the crop, columns = predicted. This is the network alone, "
           "before the ear / lap checks and the timing rule.", ""]
    for k, v in act.items():
        md += [f"#### {k}: {v['frames']} crops, accuracy {v['accuracy']}, macro-F1 {v['macro_F1']}", "",
               multi_table(v), "", f"![{k}](figures/action_confusion_{k}.png)", ""]
    return md


def summary_extra(face, phys, bm, eat):
    out = ["", "| Model | Test | Before | Before F1 / recall / accuracy | After | After F1 / recall / accuracy | Meets target after |",
           "|---|---|---|---|---|---|---|"]
    if face:
        R = {(r["model"], r["stage"]): r for r in face["rows"]}
        b, a = R[("MediaPipe + EAR", "before calibration")], R[("MediaPipe + EAR", "after calibration")]
        out.append(f"| Face mesh + EAR (eyes closed) | CEW test, 1,696 photos | default threshold {b['threshold']} | "
                   f"{b['F1']} / {b['recall']} / {b['accuracy']} | calibrated {a['threshold']} | "
                   f"{a['F1']} / {a['recall']} / {a['accuracy']} | {'yes' if a['accuracy'] >= 0.85 else 'no'} (accuracy >= 85 %) |")
    if eat:
        d = {r["model"]: r for r in eat["tables"]["drinking | SynDD test (276 clips)"]}
        b = next(r for k, r in d.items() if "v2" in k)
        a = next(r for k, r in d.items() if "v3" in k)
        out.append(f"| models/eating drinking (MobileNetV3) | drinking, SynDD 276 | v2 | {b['F1']} / {b['recall']} / "
                   f"{b['accuracy']} | v3 (product) | {a['F1']} / {a['recall']} / {a['accuracy']} | {meets(a)} |")
    if phys:
        w = next(r for r in phys["rows"] if r["model"].startswith("WESAD"))
        h = next(r for r in phys["rows"] if r["model"].startswith("HR only"))
        out.append(f"| HR / HRV drowsiness | MPD-DF, {phys['drivers_scored']} drivers, LODO | WESAD model | "
                   f"{w['F1']} / {w['recall']} / {w['accuracy']} | HR shadow (shipped) | {h['F1']} / "
                   f"{h['recall']} / {h['accuracy']} | {'yes' if (h['F1'] or 0) >= 0.85 else 'no'} |")
    if bm:
        out.append(f"| Heart-rate accuracy | BIDMC, {bm['records_scored']} records | - | - | Pi HR pipeline | "
                   f"MAE {bm['mae_bpm']} bpm, {bm['share_within_3_bpm']:.1%} of outputs <= 3 bpm | "
                   f"{'yes' if bm['mae_bpm'] <= 3 else 'no'} (<= 3 bpm) |")
    return "\n".join(out)


def summary(p2):
    R = lambda beh, s, m: row(p2, beh, s, m)  # noqa: E731
    items = [
        ("Phone / drink detector det_v2d", "phone use", SYN, COCO, V2D),
        ("Fisheye det_v2h", "phone use", SYN, V2D, V2H),
        ("Calls + texting, Action v2", "phone use", FULL, V2D, AT),
        ("Calls only, Action v2", "calls only", FULL, V2D, AT),
        ("Drinking, IR-4", "drinking", IRS, V2D, IR4),
        ("Drinking as on the Pi, held_food3", "drinking", SYN, V2D, HF),
        ("Eating, GRU", "eating", SYN, V2D, GRU),
        ("Temporal model B (drinking)", "drinking", SYN, V2D, TB),
    ]
    out = ["| Model | Test | Before (model) | Before F1 / recall / FA per h | After F1 / recall / FA per h | Meets target after |",
           "|---|---|---|---|---|---|"]
    for name, beh, s, b, a in items:
        rb, ra = R(beh, s, b), R(beh, s, a)
        out.append(f"| {name} | {beh}, {s} | {rb['model']} | {rb['F1']} / {rb['recall']} / "
                   f"{rb['false_alarms_per_h']} | {ra['F1']} / {ra['recall']} / {ra['false_alarms_per_h']} | {meets(ra)} |")
    return "\n".join(out)


def main():
    p2, p2i, bench = load()
    face, phys, bm, eat = opt("face.json"), opt("physio.json"), opt("bidmc.json"), opt("eating_pkg.json")
    act = opt("action_confusion.json") or {}
    lat = latency(bench)
    cs = p2["clip_sets"]
    fs = p2i["frozen_set"]
    md = ["# Task 6: every model before and after training (fair evaluation)",
          "",
          "What the supervisor asked for (voice note, 9 Dec 2026): for **each model**, how it was "
          "trained, the dataset, and its accuracy **before** and **after** training on the agreed "
          "metrics, then the result. Here every model in a part is scored on the **same frozen "
          "test set** with the **same counting rule** and the **same metrics**; thresholds come "
          "from validation data only. Every measured number is generated by `make_results.py` "
          "from `out/*.json`. How to re-run: [RUN.md](RUN.md).",
          "",
          "**Before** = the model as it was before our training (the stock pretrained model of the "
          "same family) or, where the starting weights cannot do the task at all, the model it "
          "replaced. **After** = our trained model. Agreed targets: recall (caught) >= 85 %, "
          "F1 >= 0.85, false alarms <= 5 per hour; heart-rate error <= 3 bpm.",
          "",
          "## Summary",
          "",
          summary(p2),
          summary_extra(face, phys, bm, eat),
          "",
          "## Metrics and counting rule (every table)",
          "",
          "- A clip is one annotated span (SynDD: the untrimmed annotation; 3MDAD / DAD: the clip "
          "folder). An alert **onset** inside the clip counts for it. An alert already on when a "
          "positive clip starts counts once. An alert already on when a **negative** clip starts "
          "counts as a false alarm if it stays on more than 1 s into the clip (without this, a "
          "model whose alert never switches off scored a perfect table; State Farm did exactly that).",
          "- TP / FN = positive clips with / without an alert. FP / TN = negative clips with / "
          "without one. Accuracy = (TP + TN) / clips; precision = TP / (TP + FP); recall = TP / "
          "(TP + FN); F1 from those two.",
          "- False alarms = every alert in a negative clip (events, not clips). **False alarms / h "
          "= false alarms / hours of all clips in that test** (positives included).",
          "- Phone use: any phone alert (call or texting) in a call or texting clip is correct. "
          "Calls only: positives = call clips, texting clips left out. Texting only: the reverse. "
          "Box and State Farm models have one phone alert and use it for both.",
          "- A 'never alert' row is in every full table (appendix).",
          "",
          *face_section(face),
          "## Part 2: Phone, drink, eat",
          "",
          "### Test sets (frozen)",
          "",
          f"- **SynDD test**: {cs['syndd']['clips']} clips, {cs['syndd']['hours']} h, the 10 test "
          "drivers of `configs/syndd_split.json`, mirror view (the 276 clips with rows in "
          "`action_v1/data/v2/syndd.csv`; three 1.0 s annotation slips and one clip with no face "
          "crop left out). Windows are the untrimmed annotation.",
          f"- **3MDAD test**: {cs['3mdad']['clips']} clips, {cs['3mdad']['hours']} h (15 subjects). "
          f"**DAD**: {cs['dad']['clips']} clips, {cs['dad']['hours']} h (3 drivers, real IR).",
          "- **The raw 3MDAD and DAD frames are no longer on disk** (`D:/rtdms-data/raw` holds only "
          "EBDD), nor the old SynDD box cache. For those sets only det_v2d (saved release runs), "
          "Action v2 (saved crops) and IR-4 (saved predictions) can be scored. So every model is "
          "in the SynDD tables, and the full-set tables mark the others NOT FOUND.",
          "- SynDD frames: 10 fps, laptop 1280x720 capture then the 640x360 driver view; every "
          "full-frame model saw the same frames. Action v2 runs on the saved 2.5 fps crops.",
          "",
          *model_sections(p2, p2i),
          *eatpkg_section(eat),
          "### 2B. Per image",
          "",
          f"One frozen set: the {fs['images']} SynDD-test frames of `action_v1/data/v2/syndd.csv` "
          f"(2.5 fps inside the 276 clips; {fs['skipped_no_frame']} without a matching frame). Phone "
          f"positives {fs['phone_pos']} (call or texting clips), drink positives {fs['drink_pos']}; "
          "all other frames are negatives. Score: box models = highest box confidence of the class "
          "(boxes cached from 0.05, so thresholds start there); State Farm = P(c1..c4) phone, "
          "P(c6) drink; Action v2 = P(call) + P(texting), P(drinking); ear / lap checks = "
          "phone-in-hand probability; held_food3 and IR-4 = P(cup) when the hand is at the mouth, "
          "else 0. Threshold = best F1 on the SynDD-val frames. False alarms per hour do not apply "
          "to single images; FP images are given instead.",
          ""]
    for task, rows in p2i["tables"].items():
        md += [f"#### {'Phone' if task == 'phone' else 'Drink'}", "", full_table(rows, lat, per_image=True), ""]
    md += physio_section(phys, bm)
    md += ["## Appendix: full per-alert tables (every model, never-alert baseline, latency)",
           "",
           "PC latency: one image at a time on this laptop's CPU with the Pi's runtimes (NCNN 4 "
           "threads, OpenCV DNN); frame-pass and crop-pass figures are means over every frame while "
           "8 workers shared the CPU. Face mesh, needed by every model except State Farm: "
           f"{bench['frame_pass_ms_per_frame_mean']['face']} ms/frame. Not a Pi measurement.",
           ""]
    order = ["phone use", "calls only", "texting only", "drinking", "eating"]
    for beh in order:
        for key, rows in p2["tables"].items():
            if key.split(" | ")[0] == beh:
                md += [f"#### {beh.capitalize()}: {key.split(' | ')[1]}", "", full_table(rows, lat), ""]
    md += confusion_section(act)
    md += ["## Not tested, and why",
           "",
           "- **Part 1, YuNet + MRL eye CNN**: the weights are not on disk (NOT FOUND); the Task 6 "
           "CEW split files were lost, so the split was rebuilt with the same sizes.",
           "- **Part 3, WESAD LOSO**: not re-run (the WESAD model is applied as shipped to MPD-DF "
           "instead, which is the test that matters for drowsiness).",
           "- **models/eating on DAD / 3MDAD clips**: its saved DAD outputs are on its own stream "
           "windows, which do not map onto the 39 release_v2 DAD clips.",
           "- **det_v2h, stock COCO YOLO26n, State Farm, held_food3, temporal model B, the live "
           "10 fps hybrid on 3MDAD and DAD**: they need full frames, which are gone. Scored on SynDD "
           "only.",
           "- **Ear crop classifier (`ear_cls_*_ncnn_model`, 3MDAD-trained)**: weights exist, but "
           "its live path is the full-mode pipeline (MediaPipe hands + pose + crop classifier, "
           "`scripts/live.py`), not run in this pass, and its own driver split (seed 1337) puts 8 "
           "of the 15 frozen 3MDAD test drivers in its training set.",
           "- **held_food3 training details**: only the weights were kept.",
           "- **IR-4 on 3MDAD**: 3MDAD is RGB, not part of the IR drinking set.",
           "- **Eating on 3MDAD / DAD**: neither set has eating clips.",
           "- **Raspberry Pi latency**: not measured in this run (laptop CPU only).",
           ""]
    (C.HERE / "results.md").write_text("\n".join(md), encoding="utf8")
    (C.HERE / "results.json").write_text(json.dumps(
        {"part1_face": face, "part2_per_alert": p2, "part2_per_image": p2i, "part2_eating_package": eat,
         "part2_action_confusion": act, "part3_heart_rate_accuracy_bidmc": bm, "part3_drowsiness_mpddf": phys,
         "latency": bench, "targets": TARGET}, indent=1, default=float), encoding="utf8")
    print("wrote results.md, results.json")


if __name__ == "__main__":
    main()
