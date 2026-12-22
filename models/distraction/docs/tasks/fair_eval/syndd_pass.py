"""One frame pass over the SynDD val + test rear-view videos: every image model sees the SAME frames.

Frames: 10 fps, resized to the laptop 1280x720 capture, then the live driver ROI view
(scripts/eval_simple.frames, the geometry of every earlier SynDD alert evaluation).
Per frame:
  face mesh (rtdms_distraction FaceMesh, laptop_webcam profile)         -> lm, ok
  det_v2d (models/det_v2d_ir_512.pt @512), det_v2h (det_v2h_fish_512.pt @512),
  stock YOLO26n COCO (yolo26n.pt @416)                                  -> boxes, conf >= 0.05
  State Farm classifier (models/phone/models/phone_cls.onnx, 224, c0..c9) -> sf probs
  Action v2 as on the Pi: scripts/hybrid.py Hybrid (INT8 NCNN, call only) -> hy_call, hy_ear, hy_probs
  held_food3 as on the Pi: scripts/held_live.py HeldLive (pose NCNN every 0.15 s, phone veto from
     the hybrid exactly as stream.py)                                    -> held_* per pose sample
Output: D:/rtdms-data/fair_eval/syndd/<video stem>.npz (cache, not committed).

python syndd_pass.py [workers=6]
"""
from __future__ import annotations

import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

OUT = C.CACHE / "syndd"
COCO_KEEP = [67, 39, 40, 41] + list(range(46, 56))  # cell phone, bottle, wine glass, cup, food
MODELS = {"v2d": (C.DIST / "models/det_v2d_ir_512.pt", 512, None),
          "v2h": (C.DIST / "models/det_v2h_fish_512.pt", 512, None),
          "coco": (C.MAIN / "models/yolo26n.pt", 416, COCO_KEEP)}


def run_video(video: str) -> str:
    import cv2
    import onnxruntime as ort
    from ultralytics import YOLO

    import eval_simple as E
    from held_live import HeldLive
    from hybrid import Hybrid
    from rtdms_distraction.config import load_pipeline_config
    from rtdms_distraction.facemesh import FaceMesh

    out = OUT / f"{Path(video).stem}.npz"
    if out.is_file():
        return f"{out.name} cached"
    t_start = time.time()
    yolos = {k: (YOLO(str(w)), sz, cls) for k, (w, sz, cls) in MODELS.items()}
    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    sf = ort.InferenceSession(str(C.DIST.parent / "phone/models/phone_cls.onnx"), so,
                              providers=["CPUExecutionProvider"])
    sf_in = sf.get_inputs()[0].name
    hy = Hybrid(C.DIST / "models/action_v2", threads=2)
    last_probs = {}
    act = hy.action

    def act_rec(g):
        p = act(g)
        last_probs["p"] = np.asarray(p, np.float32)
        return p
    hy.action = act_rec
    held = HeldLive(C.DIST / "models/held_v1", str(C.DIST / "models/yolo26n_pose_320_ncnn_model"))
    last_cls = {}
    cls_fn = held._classify

    def cls_rec(gray):
        pc, pf = cls_fn(gray)
        last_cls["p"] = (pc, pf)
        return pc, pf
    held._classify = cls_rec

    pcfg = load_pipeline_config(profile="laptop_webcam")
    mesh = None
    rec = {k: [] for k in ("t", "ok", "lm", "sf", "hy_call", "hy_ear", "hy_probs", "hy_phone_on")}
    hs = {k: [] for k in ("t", "near", "p_cup", "p_food", "on")}
    dets = {k: [] for k in MODELS}
    ms = {k: 0.0 for k in ("face", "sf", "hybrid", "held", "yolo_batch")}
    batch, bt = [], []

    def flush():
        t0 = time.perf_counter()
        for k, (m, sz, cls) in yolos.items():
            for t, r in zip(bt, m.predict(batch, imgsz=sz, conf=0.05, classes=cls, verbose=False,
                                          half=False), strict=True):
                for (a, b, c, d), kk, cf in zip(r.boxes.xyxy.cpu().numpy(),
                                                r.boxes.cls.cpu().numpy(),
                                                r.boxes.conf.cpu().numpy(), strict=True):
                    dets[k].append((t, int(kk), float(cf), a, b, c, d))
        ms["yolo_batch"] += (time.perf_counter() - t0) * 1000
        batch.clear()
        bt.clear()

    for t, view in E.frames(Path(video), 10.0):
        if mesh is None:
            h, w = view.shape[:2]
            mesh = FaceMesh(pcfg.facemesh, w, h, np.array([[w, 0, w / 2], [0, w, h / 2], [0, 0, 1.0]]))
        t0 = time.perf_counter()
        f = mesh.process(cv2.cvtColor(view, cv2.COLOR_BGR2RGB), t)
        t1 = time.perf_counter()
        lm = f.landmarks[:, :2].astype(np.float64) if f is not None else None
        x = cv2.resize(cv2.cvtColor(view, cv2.COLOR_BGR2RGB), (224, 224), interpolation=cv2.INTER_LINEAR)
        x = np.transpose(x.astype(np.float32) / 255.0, (2, 0, 1))[None]
        lo = np.asarray(sf.run(None, {sf_in: x})[0], np.float32).reshape(-1)
        e = np.exp(lo - lo.max())
        t2 = time.perf_counter()
        gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
        last_probs.clear()
        y = hy.feed(t, gray, lm)
        t3 = time.perf_counter()
        ear = y.get("ear")
        phone_on = bool(y["call"] or y["texting"] or (isinstance(ear, (int, float)) and float(ear) > 0.5))
        last_cls.clear()
        before = held.last_pose
        hl = held.feed(t, gray, lm, None, phone_on)
        t4 = time.perf_counter()
        if held.last_pose != before:  # a pose sample was taken on this frame
            pc, pf = last_cls.get("p", (np.nan, np.nan))
            hs["t"].append(t)
            hs["near"].append(bool(hl["near"]))
            hs["p_cup"].append(pc)
            hs["p_food"].append(pf)
            hs["on"].append(bool(hl["eating_drinking"]))
        rec["t"].append(t)
        rec["ok"].append(lm is not None)
        rec["lm"].append(lm.astype(np.float32) if lm is not None else np.zeros((478, 2), np.float32))
        rec["sf"].append(e / e.sum())
        rec["hy_call"].append(bool(y["call"]))
        rec["hy_ear"].append(np.nan if ear is None else float(ear))
        rec["hy_probs"].append(last_probs.get("p", np.full(7, np.nan, np.float32)))
        rec["hy_phone_on"].append(phone_on)
        ms["face"] += (t1 - t0) * 1000
        ms["sf"] += (t2 - t1) * 1000
        ms["hybrid"] += (t3 - t2) * 1000
        ms["held"] += (t4 - t3) * 1000
        batch.append(view)
        bt.append(t)
        if len(batch) == 32:
            flush()
    if batch:
        flush()
    if mesh is not None:
        mesh.close()
    n = max(1, len(rec["t"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out, t=np.array(rec["t"]), ok=np.array(rec["ok"]), lm=np.array(rec["lm"], np.float32),
        sf=np.array(rec["sf"], np.float32), hy_call=np.array(rec["hy_call"]),
        hy_ear=np.array(rec["hy_ear"], np.float32), hy_probs=np.array(rec["hy_probs"], np.float32),
        hy_phone_on=np.array(rec["hy_phone_on"]),
        held_t=np.array(hs["t"]), held_near=np.array(hs["near"]),
        held_p_cup=np.array(hs["p_cup"], np.float32), held_p_food=np.array(hs["p_food"], np.float32),
        held_on=np.array(hs["on"]),
        **{f"det_{k}": np.array(v, np.float64).reshape(-1, 7) for k, v in dets.items()},
        ms_per_frame=np.array([ms[k] / n for k in ("face", "sf", "hybrid", "held", "yolo_batch")]),
        ms_keys=np.array(["face", "sf", "hybrid", "held", "yolo3_batched_gpu"]))
    return f"{out.name} {n} frames {time.time() - t_start:.0f}s"


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    videos = sorted({c["video"] for sp in ("test", "val") for c in C.syndd_clips(sp)})
    OUT.mkdir(parents=True, exist_ok=True)
    log = open(OUT / "pass.log", "a", encoding="utf8")
    print(f"{len(videos)} videos, {workers} workers", file=log, flush=True)
    with ProcessPoolExecutor(workers) as ex:
        futs = {ex.submit(run_video, v): v for v in videos}
        for f in as_completed(futs):
            try:
                msg = f.result()
            except Exception:  # noqa: BLE001
                msg = f"FAILED {futs[f]}\n{traceback.format_exc()}"
            print(time.strftime("%H:%M:%S"), msg, file=log, flush=True)
    print("DONE", file=log, flush=True)


if __name__ == "__main__":
    main()
