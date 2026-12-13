"""Part 2 (phone / drink / eat), per alert: every model -> alert intervals -> common.score().

Inputs (caches built by syndd_pass.py, crops_pass.py, heldobj_events.py, and the surviving
action_v1/runs/release_v2 det_v2d runs on 3MDAD / DAD). Thresholds: the model's shipped value
when it was chosen on validation data; otherwise picked HERE on SynDD-val (10 drivers, 268 clips)
by the objective of the IR evaluation, recall - 0.02 x false alarms per hour, never on test.

python score_part2.py   -> out/part2_alerts.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

FRAME = C.CACHE / "syndd"
CROPS = C.CACHE / "crops"
DET_NAMES = {"v2d": {0: "phone", 1: "drink", 2: "food"}, "v2h": {0: "phone", 1: "drink", 2: "food"},
             "coco": {67: "phone", 39: "drink", 40: "drink", 41: "drink",
                      **{k: "food" for k in range(46, 56)}}}
GRID = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7, 0.8, 0.9]
SF_PHONE = [1, 2, 3, 4]  # c1..c4 -> phone (models/phone config.py collapse map)


# --------------------------------------------------------------------------- SynDD frame pass
@lru_cache(maxsize=None)
def frame(stem):
    z = np.load(FRAME / f"{stem}.npz")
    return {k: z[k] for k in z.files}


def replay(stem, det_fn):
    """Release simple rules (texting rule off, as eval_simple.replay) on (t, face, boxes);
    det_fn(z) -> {round(t,4): [Detection]}."""
    from rtdms_distraction.config import load_rules_config
    from rtdms_distraction.simple_rules import SimpleRules
    from rtdms_distraction.types import FaceObservation
    import dataclasses

    z = frame(stem)
    by_t = det_fn(z)
    rules = SimpleRules(dataclasses.replace(load_rules_config().simple, texting=False))
    ev, open_, t = {"phone": [], "drinking": [], "eating": []}, {}, 0.0
    for t, ok, lm in zip(z["t"], z["ok"], z["lm"], strict=True):
        face = FaceObservation(lm.astype(np.float64), None, None, None, "none", None, "geometric",
                               0.0) if ok else None
        out = rules.update(float(t), face, by_t.get(round(float(t), 4), []))
        for b, st in out.items():
            if b not in ev:
                continue
            if st["level"] == "alert" and b not in open_:
                open_[b] = float(t)
            elif st["level"] != "alert" and b in open_:
                ev[b].append((open_.pop(b), float(t)))
    for b, s in open_.items():
        ev[b].append((s, float(t)))
    return ev


def det_boxes(model, conf):
    from rtdms_distraction.types import Box, Detection

    def fn(z):
        by_t = defaultdict(list)
        for t, k, cf, a, b, c, d in z[f"det_{model}"]:
            n = DET_NAMES[model].get(int(k))
            if n is not None and cf >= conf[n]:
                by_t[round(float(t), 4)].append(Detection(n, float(cf), Box(float(a), float(b),
                                                                           float(c), float(d))))
        return by_t
    return fn


def sf_boxes(thr):
    from rtdms_distraction.types import Box, Detection

    def fn(z):
        p = z["sf"][:, SF_PHONE].sum(1)
        return {round(float(t), 4): [Detection("phone", float(q), Box(0, 0, 1, 1))]
                for t, q in zip(z["t"], p, strict=True) if q >= thr}
    return fn


def held_food_events(stem, thr):
    """held_food3 food class with the live drinking rule (>= 3 of the last 5 samples on, <= 1 off),
    on the same hand-at-mouth samples (phone veto already applied by HeldLive)."""
    z = frame(stem)
    win, on, ev, start = [], False, [], None
    for t, near, pf in zip(z["held_t"], z["held_near"], z["held_p_food"], strict=True):
        win = (win + [bool(near) and not np.isnan(pf) and pf >= thr])[-5:]
        if not on and sum(win) >= 3:
            on, start = True, float(t)
        elif on and sum(win) <= 1:
            on = False
            ev.append((start, float(t)))
    if on:
        ev.append((start, float(z["held_t"][-1])))
    return ev


# --------------------------------------------------------------------------- crops (all sets)
@lru_cache(maxsize=None)
def crops(ds, split):
    z = np.load(CROPS / f"{ds}_{split}.npz")
    return {k: z[k] for k in z.files}


def action_events(ds, split, config):
    """clip -> {alert: [(s, e)]} for Action v2 on the 2.5 fps crops.
    config 'pi': scripts/hybrid.py as run by stream.py --hybrid (call only, eating/texting
    zeroed, ear checked when the top class is call / drinking / hand_on_face, path A + B).
    config 'task6': evaluate_v2 'v2' (action_v1/src/alerts.py, call + texting, lap check 0.4)."""
    z = crops(ds, split)
    from hybrid_alerts import CLASSES
    out = defaultdict(lambda: defaultdict(list))
    order = defaultdict(list)
    for i, c in enumerate(z["clip"]):
        order[str(c)].append(i)
    for clip, idx in order.items():
        idx.sort(key=lambda i: z["t"][i])
        if config == "pi":
            from hybrid_alerts import AlertLogic
            lg = AlertLogic(alerts=("call",), use_talk=False, phone_p=0.5)
        else:
            sys.path.insert(0, str(C.DIST / "action_v1" / "src"))
            from alerts import AlertLogic as OldLogic
            lg = OldLogic(classes=CLASSES, alerts=("call", "texting"), lap_p=0.4, use_talk=False,
                          min_p={"texting": 0.0})
        start, t = {}, 0.0
        for i in idx:
            t = float(z["t"][i])
            p = z["act"][i].astype(np.float64)
            if np.isnan(p).any():
                continue
            ears = [x for x in (z["ear_r"][i], z["ear_l"][i]) if not np.isnan(x)]
            if config == "pi":
                p = p.copy()
                p[[CLASSES.index("eating"), CLASSES.index("texting")]] = 0.0
                top = CLASSES[int(p.argmax())]
                ear = float(max(ears)) if ears and top in ("call", "drinking", "hand_on_face") else None
                st, _ = lg.update(t, list(p), ear, float(z["lip"][i]))
            else:
                st, _ = lg.update(t, list(p), float(max(ears)) if ears else None, float(z["lip"][i]),
                                  float(z["lap"][i]))
            for a, on in st.items():
                if on and a not in start:
                    start[a] = t
                elif not on and a in start:
                    out[clip][a].append((start.pop(a), t))
        for a, s in start.items():
            out[clip][a].append((s, t))
    return out


# --------------------------------------------------------------------------- release / held-object
@lru_cache(maxsize=None)
def release(ds):
    import evaluate_v2 as E
    return {c: rel for c, (_cls, _side, _s, _e, _fr, rel) in E.load_release_clips(ds).items()}


@lru_cache(maxsize=None)
def heldobj():
    return json.loads((C.CACHE / "heldobj_events.json").read_text())


@lru_cache(maxsize=None)
def temporal_events():
    """experiments/temporal_model.py (model B: causal 1D conv on face + det_v2d box features,
    trained on SynDD train drivers) with its saved weights, normalisation and the thresholds it
    picked on SynDD-val ([phone, drinking, eating]). Its feature function reads the old
    eval_cache layout, so the frame pass's faces + det_v2d boxes (same weights, same 10 fps
    view) are written in that layout under D:/rtdms-data/fair_eval/compat."""
    import torch

    import temporal_model as TM
    comp = C.CACHE / "compat"
    (comp / "faces").mkdir(parents=True, exist_ok=True)
    (comp / "dets").mkdir(parents=True, exist_ok=True)
    stems = sorted(p.stem for p in FRAME.glob("*.npz"))
    for s in stems:
        z = frame(s)
        if not (comp / "faces" / f"{s}.npz").is_file():
            np.savez(comp / "faces" / f"{s}.npz", t=z["t"], ok=z["ok"], lm=z["lm"])
            np.save(comp / "dets" / f"{s}.npy", z["det_v2d"])
    TM.FACES, TM.DETS = comp / "faces", comp / "dets"
    ck = torch.load(TM.OUT / "B_temporal_model.pt", weights_only=False)
    net = TM.Net()
    net.load_state_dict(ck["state"])
    data = []
    for s in stems:
        t, x = TM.features(Path(s + ".mp4"))
        data.append((s, t, x, None, None))
    ev = TM.events_from(TM.predict(net, data, ck["mu"], ck["sd"]), ck["thr"])
    return ev, [float(x) for x in ck["thr"]]


# --------------------------------------------------------------------------- models
class Model:
    """name, sets it covers, and events(clip, behaviour) -> [(s, e)] for 'phone', 'call',
    'texting', 'drinking', 'eating' (None = not produced for that clip's dataset)."""

    def __init__(self, name, threshold, source, fn, covers, latency=None):
        self.name, self.threshold, self.source, self.fn, self.covers = name, threshold, source, fn, covers
        self.latency = latency

    def events(self, clip, beh):
        if clip["ds"] not in self.covers:
            return None
        return self.fn(clip, beh)


def video_cache(fn):
    cache = {}

    def get(stem):
        if stem not in cache:
            cache[stem] = fn(stem)
        return cache[stem]
    return get


def syndd_replay_model(get):
    def f(clip, beh):
        ev = get(clip["stem"])
        key = {"call": "phone", "texting": "phone"}.get(beh, beh)
        return ev.get(key, [])
    return f


def pick_threshold(make, behaviours, val_clips, grid=GRID):
    """make(thr) -> Model; pick thr per behaviour on SynDD-val by recall - 0.02 FA/h."""
    best = {}
    trace = {}
    for thr in grid:
        m = make(thr)
        for beh, pos in behaviours.items():
            r = C.score(val_clips, lambda c: m.events(c, beh), pos)
            obj = (r["recall"] or 0) - 0.02 * (r["false_alarms_per_h"] or 0)
            trace.setdefault(beh, []).append((thr, r["recall"], r["false_alarms_per_h"], round(obj, 4)))
            if beh not in best or obj > best[beh][0] + 1e-12:
                best[beh] = (obj, thr)
    return {b: v[1] for b, v in best.items()}, trace


def build_models(val_clips):
    models, notes = [], {}
    never = Model("never alert", "-", "baseline", lambda c, b: [], {"syndd", "3mdad", "dad"})
    models.append(never)

    # det_v2d: shipped thresholds (10 SynDD validation drivers, model card)
    v2d_conf = {"phone": .40, "drink": .45, "food": .40}
    v2d_get = video_cache(lambda s: replay(s, det_boxes("v2d", v2d_conf)))

    def v2d_fn(clip, beh):
        if clip["ds"] == "syndd":
            return syndd_replay_model(v2d_get)(clip, beh)
        rel = release(clip["ds"]).get(clip["clip"], {})
        return rel.get({"call": "phone", "texting": "phone"}.get(beh, beh), [])
    models.append(Model("det_v2d (release rules)", "phone 0.40 / drink 0.45 / food 0.40",
                        "shipped; chosen on SynDD-val (models/README.md)", v2d_fn,
                        {"syndd", "3mdad", "dad"}))

    # det_v2h: shipped phone 0.35, drink 0.55; food not documented -> picked on val
    def v2h_make(food):
        conf = {"phone": .35, "drink": .55, "food": food}
        get = video_cache(lambda s: replay(s, det_boxes("v2h", conf)))
        return Model("det_v2h", None, None, syndd_replay_model(get), {"syndd"})
    thr, notes["det_v2h"] = pick_threshold(v2h_make, {"eating": {"eating"}}, val_clips)
    m = v2h_make(thr["eating"])
    m.name, m.threshold = "det_v2h (fisheye fine-tune, release rules)", f"phone 0.35 / drink 0.55 / food {thr['eating']}"
    m.source = "phone, drink shipped (models/README.md); food picked on SynDD-val"
    models.append(m)

    # stock YOLO26n COCO @416: all three picked on val
    def coco_make(t):
        get = video_cache(lambda s: replay(s, det_boxes("coco", {"phone": t, "drink": t, "food": t})))
        return Model("coco", None, None, syndd_replay_model(get), {"syndd"})
    thr, notes["coco"] = pick_threshold(coco_make, {"phone": {"call", "texting"},
                                                    "drinking": {"drinking"}, "eating": {"eating"}},
                                        val_clips)
    conf = {"phone": thr["phone"], "drink": thr["drinking"], "food": thr["eating"]}
    get = video_cache(lambda s, cf=dict(conf): replay(s, det_boxes("coco", cf)))
    models.append(Model("stock YOLO26n COCO (release rules)",
                        f"phone {conf['phone']} / drink {conf['drink']} / food {conf['food']}",
                        "picked on SynDD-val", syndd_replay_model(get), {"syndd"}))

    # State Farm classifier: P(c1..c4) as a phone 'box' through the same 1 s phone rule
    def sf_make(t):
        get = video_cache(lambda s: replay(s, sf_boxes(t)))
        return Model("sf", None, None, syndd_replay_model(get), {"syndd"})
    thr, notes["state_farm"] = pick_threshold(sf_make, {"phone": {"call", "texting"}}, val_clips,
                                              [0.3, 0.4, 0.5, 0.55, 0.6, 0.7, 0.8, 0.9, 0.95])
    sf_thr = thr["phone"]
    get = video_cache(lambda s, t=sf_thr: replay(s, sf_boxes(t)))
    sf = Model("State Farm classifier (models/phone ONNX)", f"P(phone) {sf_thr}",
               "picked on SynDD-val (the package default 0.55 was not chosen on our data)",
               syndd_replay_model(get), {"syndd"})
    sf.fn_phone_only = True
    models.append(sf)

    # Action v2, Pi config, on crops (all sets)
    ae = {}

    def act_fn(config):
        def f(clip, beh):
            key = (clip["ds"], "test", config)
            if key not in ae:
                ae[key] = action_events(clip["ds"], "test", config)
            ev = ae[key].get(clip["clip"], {})
            if beh == "phone":
                return sorted(ev.get("call", []) + ev.get("texting", []))
            if beh in ("call", "texting"):
                return ev.get(beh, [])
            return None
        return f
    models.append(Model("Action v2 hybrid as on the Pi (stream.py --hybrid: calls only), crops 2.5 fps",
                        "ear 0.5, 70 % of 2 s (hybrid_alerts.py)",
                        "shipped; chosen on SynDD-val (action_v1 DECISIONS)", act_fn("pi"),
                        {"syndd", "3mdad", "dad"}))
    models.append(Model("Action v2 + lap texting check (Task 6 v3 config), crops 2.5 fps",
                        "ear 0.5, lap 0.4, texting min_p 0", "shipped; chosen on SynDD-val (D18/D19)",
                        act_fn("task6"), {"syndd", "3mdad", "dad"}))

    # Action v2 live on the 10 fps SynDD frames (Hybrid class itself)
    def hy_live(clip, beh):
        z = frame(clip["stem"])
        ev = C.intervals(z["t"], z["hy_call"])
        return ev if beh in ("phone", "call") else ([] if beh == "texting" else None)
    models.append(Model("Action v2 hybrid as on the Pi, live 10 fps frames (SynDD only)",
                        "ear 0.5, 70 % of 2 s", "shipped", hy_live, {"syndd"}))

    # Drinking: IR-4 (held-object events), held_food3 (live HeldLive state)
    ho = heldobj()

    def ir4_fn(clip, beh):
        if beh != "drinking":
            return None
        key = clip["stem"] if clip["ds"] == "syndd" else clip["clip"]
        return ho["ir4"]["events"][clip["ds"]].get(key)
    p = ho["ir4"]["params"]
    models.append(Model("IR-4 cup model (hand at mouth + cup, phone veto)",
                        f"p {p['p']}, x {p['x']}, window {p['window']} s",
                        "picked on IR validation = SynDD-val (camsim_light/results.json)", ir4_fn,
                        {"syndd", "dad"}))

    def held_fn(clip, beh):
        if beh != "drinking":
            return None
        z = frame(clip["stem"])
        return C.intervals(z["held_t"], z["held_on"])
    models.append(Model("held_food3 (stream.py --held, live HeldLive)",
                        "P(cup)+P(food) 0.5, 3 of 5 on / 1 of 5 off",
                        "held_params.json p (picked on IR val for IR-4; reused by the Pi for held_food3)",
                        held_fn, {"syndd"}))

    # Eating: GRU (held-object), held_food3 food class (thr on val)
    def gru_fn(clip, beh):
        if beh != "eating":
            return None
        return ho["eat_gru"]["events"].get(clip["stem"])
    models.append(Model("Eating GRU (IR head, phone veto + no eating while drinking)",
                        f"mean P(eating) over {ho['eat_gru']['m']} samples > {ho['eat_gru']['thr']}",
                        "picked on SynDD-val (eat_fusion.json)", gru_fn, {"syndd"}))

    def tm_fn(clip, beh):
        ev, _ = temporal_events()
        key = {"call": "phone", "texting": "phone"}.get(beh, beh)
        return ev.get(clip["stem"], {}).get(key, [])
    tm_thr = temporal_events()[1]
    models.append(Model("Temporal model B (experiments/temporal_model.py, det_v2d features)",
                        f"phone {tm_thr[0]} / drink {tm_thr[1]} / eat {tm_thr[2]}",
                        "saved with the model; picked on SynDD-val (B_temporal_model.pt)", tm_fn,
                        {"syndd"}))

    def hf_make(t):
        g = video_cache(lambda s: held_food_events(s, t))
        return Model("hf", None, None, lambda c, b: g(c["stem"]) if b == "eating" else None, {"syndd"})
    thr, notes["held_food3_food"] = pick_threshold(hf_make, {"eating": {"eating"}}, val_clips,
                                                   [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95])
    m = hf_make(thr["eating"])
    m.name, m.threshold = "held_food3 food class (same gate, 3 of 5 rule)", f"P(food) {thr['eating']}"
    m.source = "picked on SynDD-val"
    models.append(m)
    return models, notes


TABLES = {
    # name: (behaviour alert, positive classes, negative filter)
    "phone use": ("phone", {"call", "texting"}, None),
    "calls only": ("call", {"call"}, lambda c: c["cls"] != "texting"),
    "texting only": ("texting", {"texting"}, lambda c: c["cls"] != "call"),
    "drinking": ("drinking", {"drinking"}, None),
    "eating": ("eating", {"eating"}, None),
}
SETS = {
    "phone use": {"SynDD test (276 clips)": ["syndd"],
                  "SynDD + 3MDAD + DAD (540 clips)": ["syndd", "3mdad", "dad"]},
    "drinking": {"SynDD test (276 clips)": ["syndd"], "SynDD + DAD, IR (315 clips)": ["syndd", "dad"]},
    "eating": {"SynDD test (276 clips)": ["syndd"]},
}
SETS["calls only"] = SETS["texting only"] = SETS["phone use"]


def phone_alert_for(model, beh):
    """Models with one phone alert (boxes, State Farm) use it for calls and texting alike."""
    single = not model.name.startswith("Action v2")
    return "phone" if single and beh in ("call", "texting") else beh


def main():
    clips = {"syndd": C.syndd_clips("test"), "3mdad": C.release_clips("3mdad"),
             "dad": C.release_clips("dad")}
    val = C.syndd_clips("val")
    models, notes = build_models(val)
    res = {"clip_sets": {k: dict(clips=len(v), hours=round(sum(c["e"] - c["s"] for c in v) / 3600, 3))
                         for k, v in clips.items()},
           "val_threshold_search": notes, "tables": {}}
    for table, (beh, pos, negf) in TABLES.items():
        for set_name, dss in SETS[table].items():
            rows = []
            cl = [c for ds in dss for c in clips[ds]]
            for m in models:
                b = phone_alert_for(m, beh)
                if all(m.events(c, b) is None for c in clips["syndd"]):
                    continue  # the model does not do this behaviour at all
                missing = sorted({c["ds"] for c in cl if m.events(c, b) is None})
                if missing:
                    rows.append(dict(model=m.name, result="NOT FOUND",
                                     why=f"no output for {', '.join(missing)}: the raw frames are not "
                                         "on disk (checked D:/rtdms-data/raw: only ebdd; "
                                         "D:/rtdms-data/eval_cache: missing)"))
                    continue
                r = C.score(cl, lambda c: m.events(c, b), pos, negf)
                rows.append(dict(model=m.name, threshold=m.threshold, threshold_source=m.source, **r))
            res["tables"][f"{table} | {set_name}"] = rows
    C.OUT.mkdir(parents=True, exist_ok=True)
    (C.OUT / "part2_alerts.json").write_text(json.dumps(res, indent=1, default=float))
    for k, rows in res["tables"].items():
        print("==", k)
        for r in rows:
            if "TP" in r:
                print(f"  {r['model'][:60]:60s} TP {r['TP']:3d} FP {r['FP']:3d} FN {r['FN']:3d} "
                      f"TN {r['TN']:3d} R {r['recall']} P {r['precision']} F1 {r['F1']} "
                      f"FA {r['false_alarms']} FA/h {r['false_alarms_per_h']}")
            else:
                print(f"  {r['model'][:60]:60s} {r['result']}")


if __name__ == "__main__":
    main()
