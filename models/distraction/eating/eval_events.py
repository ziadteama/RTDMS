#!/usr/bin/env python3
"""Event-level test of eating (and its overlap with drinking) on whole Drive&Act videos (PC).

    python eating/eval_events.py --ann D:/RTDMS_DataSet/iccv_activities_3s \
        --videos D:/RTDMS_DataSet/inner_mirror --split val --sweep     # choose rule params
    python eating/eval_events.py --ann ... --videos ... --split test   # final report, once

Every video of the split's drivers is played at ~10 fps like the Pi: face mesh on a head crop
every frame (chewing), pose + the 128 px mouth-hand crop every 0.15 s, then BOTH
- the unchanged drinking check (held_food3.onnx, held_live's 3-of-5 window, P(cup)+P(food)), and
- eating (eat_mouth.onnx + rtdms_distraction.eating.EatingRule), and the resolve step.
Per-sample results are cached in <cache>/<video>.npz (model + video), so --sweep only re-runs
the rule. Ground truth: Drive&Act mid-level spans (eating, drinking) of the same videos.

Reported: eating events caught, eating false alarms / hour (onsets outside eating spans, over
non-eating time), drinking events caught raw vs after resolve, and overlap seconds (drinking
shown during eating spans, eating shown during drinking spans) before vs after resolve.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from collections import deque
from pathlib import Path

import _paths  # noqa: F401
import cv2
import numpy as np
from eating_live import EatMouthModel
from held_live import crop_input, grip_crop, square
from held_runtime import K, pose_mouth, square_cover

from rtdms_distraction import datasets as D
from rtdms_distraction.config import ChewingConfig, FaceMeshConfig
from rtdms_distraction.eating import EatingParams, EatingRule, resolve
from rtdms_distraction.facemesh import FaceAnalyzer, MediaPipeFaceMesh
from rtdms_distraction.rules import ChewingDetector

POSE_DT, MESH = 0.15, 256
DRINK_WIN, DRINK_ON, DRINK_OFF = 5, 3, 1  # held_live.py
GRACE_S = 5.0  # an alert up to this long after a span still counts for it


# --------------------------------------------------------------------------- tracing (slow)


def model_tag(*files: Path) -> str:
    h = hashlib.sha1()
    for f in files:
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


def driver_kp(result):
    kps = result.keypoints
    if kps is None or kps.data is None or len(kps.data) == 0:
        return None
    best = int(result.boxes.conf.argmax()) if result.boxes is not None else 0
    return kps.data[best].cpu().numpy().astype(np.float64)


def trace_video(video: Path, pose, eat: EatMouthModel, drink_net, fit: dict, pose_imgsz: int):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    every = max(1, round(fps / 10))
    mesh = MediaPipeFaceMesh(FaceMeshConfig(), MESH, MESH)
    analyzer = FaceAnalyzer(np.array([[MESH, 0, MESH / 2], [0, MESH, MESH / 2], [0, 0, 1.0]]))
    frames, samples = [], []
    kp, last_pose, last_mesh = None, -1e9, None
    i = -1
    while True:
        ok = cap.grab()
        i += 1
        if not ok:
            break
        if i % every:
            continue
        ok, img = cap.retrieve()
        if not ok:
            break
        t = i / fps
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if t - last_pose >= POSE_DT or kp is None:
            kp = driver_kp(pose.predict(img, imgsz=pose_imgsz, conf=0.3, verbose=False)[0])
        # face mesh on a head crop around the pose head points
        lm = None
        head = pose_mouth(kp, fit) if kp is not None else None
        if head is not None:
            side = 2.2 * head[1]
            center = kp[0, :2]
            crop = square(gray, center, side, MESH)
            raw = mesh.process(cv2.cvtColor(crop, cv2.COLOR_GRAY2RGB), t)
            if raw is not None:
                obs = analyzer.analyze(raw)
                frames.append((t, obs.jaw_open if obs.jaw_open is not None else np.nan,
                               1.0 if obs.jaw_source == "blendshape" else 0.0, obs.lip_ratio))
                origin = center - side / 2
                lm = origin + raw.pixels * (side / MESH)
                last_mesh = (t, (lm[13] + lm[14]) / 2, float(np.linalg.norm(lm[10] - lm[152])))
        if t - last_pose < POSE_DT:
            continue
        last_pose = t
        mouth = fh = None
        if lm is not None:
            _, mouth, fh = last_mesh
        elif last_mesh is not None and t - last_mesh[0] <= 1:
            _, mouth, fh = last_mesh
        elif head is not None:
            mouth, fh = head
        near, probs, obj = False, (np.nan, np.nan, np.nan), np.nan
        if mouth is not None and kp is not None and fh and fh > 1:
            d, crop = grip_crop(kp, np.asarray(mouth), fh)
            near = d is not None and d <= K
            if near:
                c128 = square_cover(gray, *crop)
                p = eat(c128)
                probs = (p["food"], p["cup"], p["empty"])
                drink_net.setInput(crop_input(c128))
                q = drink_net.forward().reshape(-1)  # cup_bottle, empty_hand, food
                obj = float(q[0] + q[2])
        samples.append((t, float(near), *probs, obj))
    cap.release()
    mesh.close()
    return dict(frames=np.array(frames, np.float64).reshape(-1, 4),
                samples=np.array(samples, np.float64).reshape(-1, 6),
                duration=i / fps)


# --------------------------------------------------------------------------- replay (fast)


def replay(tr: dict, params: EatingParams, p_drink: float, chew_cfg: ChewingConfig) -> dict:
    """Per pose sample: drinking raw, eating, and both after resolve."""
    rule, chew = EatingRule(params), ChewingDetector(chew_cfg)
    window: deque = deque(maxlen=DRINK_WIN)
    drink_on = False
    fr, sa = tr["frames"], tr["samples"]
    j = 0
    out = np.zeros((len(sa), 5))  # t, drink_raw, eat_raw, drink_shown, eat_shown
    for k, (t, near, food, cup, _empty, obj) in enumerate(sa):
        while j < len(fr) and fr[j, 0] <= t:
            tj, jaw, src, lip = fr[j]
            if np.isfinite(jaw):
                chew.update(tj, jaw, "blendshape" if src else "geometric", lip)
            j += 1
        near = bool(near)
        window.append(near and np.isfinite(obj) and obj >= p_drink)
        hits = sum(window)
        if not drink_on and hits >= DRINK_ON:
            drink_on = True
        elif drink_on and hits <= DRINK_OFF:
            drink_on = False
        e = rule.update(t, near, None if np.isnan(food) else food,
                        None if np.isnan(cup) else cup, chew.analyze().chewing)
        ds, es = resolve(drink_on, e)
        out[k] = (t, drink_on, e["eating"], ds, es)
    return dict(t=out[:, 0], drink_raw=out[:, 1] > 0, eat=out[:, 2] > 0,
                drink=out[:, 3] > 0, eat_shown=out[:, 4] > 0)


def merge(spans, gap=3.0):
    out = []
    for s, e in sorted(spans):
        if out and s - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def score(rep: dict, gt: dict, duration: float) -> dict:
    t = rep["t"]
    dt = np.diff(t, append=t[-1] + POSE_DT) if len(t) else t

    def caught(spans, on):
        return sum(bool(on[(t >= s) & (t <= e + GRACE_S)].any()) for s, e in spans)

    def inside(spans, on):
        m = np.zeros(len(t), bool)
        for s, e in spans:
            m |= (t >= s) & (t <= e)
        return float((dt * (on & m)).sum())

    eat_sp, drink_sp = gt["eating"], gt["drinking"]
    on = rep["eat_shown"]
    onsets = t[1:][on[1:] & ~on[:-1]] if len(t) > 1 else np.array([])
    fa = sum(not any(s - 2 <= o <= e + GRACE_S for s, e in eat_sp) for o in onsets)
    eat_time = sum(e - s for s, e in eat_sp)
    return dict(
        eat_events=len(eat_sp), eat_caught=caught(eat_sp, on), eat_fa=fa,
        non_eat_h=max(0.0, duration - eat_time) / 3600,
        drink_events=len(drink_sp), drink_caught_raw=caught(drink_sp, rep["drink_raw"]),
        drink_caught=caught(drink_sp, rep["drink"]),
        drink_during_eating_s_raw=inside(eat_sp, rep["drink_raw"]),
        drink_during_eating_s=inside(eat_sp, rep["drink"]),
        eat_during_drinking_s=inside(drink_sp, on))


def total(per_video: dict) -> dict:
    keys = next(iter(per_video.values())).keys()
    s = {k: sum(v[k] for v in per_video.values()) for k in keys}
    s["eat_recall"] = s["eat_caught"] / s["eat_events"] if s["eat_events"] else None
    s["eat_fa_per_h"] = s["eat_fa"] / s["non_eat_h"] if s["non_eat_h"] else None
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in s.items()}


GRID = dict(p_food=[0.4, 0.5, 0.6, 0.7], margin=[0.1, 0.2, 0.3], min_bites=[2, 3],
            chew_after_s=[4.0, 6.0, 8.0], bite_window_s=[20.0, 30.0])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ann", type=Path, required=True, help="Drive&Act annotations folder")
    ap.add_argument("--videos", type=Path, required=True, help="inner_mirror videos folder")
    ap.add_argument("--split", choices=["train", "val", "test", "all"], default="val")
    ap.add_argument("--models", type=Path, default=_paths.EATING)
    ap.add_argument("--held", type=Path, default=_paths.HELD)
    ap.add_argument("--pose", default="yolo26n-pose.pt")
    ap.add_argument("--pose-imgsz", type=int, default=320, help="320 = what the Pi runs")
    ap.add_argument("--cache", type=Path, default=Path("D:/rtdms-data/eating/traces"))
    ap.add_argument("--sweep", action="store_true", help="choose rule params on this split")
    ap.add_argument("--max-fa", type=float, default=5.0, help="sweep: max eating FA / hour")
    ap.add_argument("--out", type=Path, help="report JSON (default <cache>/report_<split>.json)")
    a = ap.parse_args()

    split = json.loads(_paths.SPLIT.read_text())
    held_split = set(split["val"]) | set(split["test"])
    segs = D.driveact(a.ann, a.videos)

    def in_split(drv):
        return (a.split == "all" or (a.split == "train" and drv not in held_split)
                or drv in split.get(a.split, []))

    videos: dict[Path, dict] = {}
    for s in segs:
        if in_split(s.driver):
            g = videos.setdefault(s.video, {"eating": [], "drinking": [], "driver": s.driver})
            if s.label in ("eating", "drinking"):
                g[s.label].append((s.start_s, s.end_s))
    print(f"{a.split}: {len(videos)} videos, "
          f"{len({g['driver'] for g in videos.values()})} drivers", flush=True)

    tag = model_tag(a.models / "eat_mouth.onnx", a.held / "held_food3.onnx")
    a.cache.mkdir(parents=True, exist_ok=True)
    traces = {}
    pose = eat = drink_net = fit = None
    for v in sorted(videos):
        f = a.cache / f"{v.parent.name}_{v.stem}_{tag}.npz"
        if not f.is_file():
            if pose is None:
                from ultralytics import YOLO  # PC only

                pose = YOLO(a.pose)
                eat = EatMouthModel(a.models)
                drink_net = cv2.dnn.readNetFromONNX(str(a.held / "held_food3.onnx"))
                fit = json.loads((a.held / "mouth_fit.json").read_text())
            print(f"  tracing {v.parent.name}/{v.name}", flush=True)
            np.savez_compressed(f, **trace_video(v, pose, eat, drink_net, fit, a.pose_imgsz))
        z = np.load(f)
        traces[v] = dict(frames=z["frames"], samples=z["samples"], duration=float(z["duration"]))

    held_params = json.loads((a.held / "held_params.json").read_text())
    p_drink = float((held_params.get("params") or {}).get("p", 0.5))
    chew_cfg = ChewingConfig()
    gts = {v: {"eating": merge(g["eating"]), "drinking": merge(g["drinking"])}
           for v, g in videos.items()}

    def run(params: EatingParams) -> tuple[dict, dict]:
        per = {f"{v.parent.name}/{v.stem}": score(replay(traces[v], params, p_drink, chew_cfg),
                                                   gts[v], traces[v]["duration"])
               for v in traces}
        return total(per), per

    pf = a.models / "eating_params.json"
    params = EatingParams.from_dict(json.loads(pf.read_text()).get("params")
                                    if pf.is_file() else None)
    if a.sweep:
        best = None
        for combo in itertools.product(*GRID.values()):
            p = EatingParams(**{**params.__dict__, **dict(zip(GRID, combo, strict=True))})
            tot, _ = run(p)
            fa = tot["eat_fa_per_h"] or 0.0
            key = (fa <= a.max_fa, tot["eat_recall"] or 0.0, -fa)
            if best is None or key > best[0]:
                best = (key, p, tot)
        _, params, tot = best
        chosen = (f"Drive&Act {a.split} drivers {sorted(split.get(a.split, []))}, "
                  f"max {a.max_fa} FA/h")
        pf.write_text(json.dumps({"params": params.__dict__, "chosen_on": chosen,
                                  "result": tot}, indent=1))
        print(f"chosen -> {pf}: {params.__dict__}")
    tot, per = run(params)
    report = {"split": a.split, "params": params.__dict__, "total": tot, "per_video": per}
    out = a.out or a.cache / f"report_{a.split}.json"
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(tot, indent=1))
    print(f"report -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
