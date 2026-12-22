"""PC latency per frame / crop, one image at a time on this laptop's CPU, with the runtimes the Pi
uses: raw NCNN (4 threads) for the YOLO exports, OpenCV DNN for the ONNX models (the Pi has no
onnxruntime). Model forward only (letterbox / resize included, no box decoding). Median of 100
runs after 10 warm-up runs on a real SynDD driver-view frame (640x360) and a 128 px crop of it.
Face mesh, State Farm, the live hybrid and held_food3 per-frame costs come from the frame pass
(mean over every frame; syndd_pass.py ms_per_frame), the Action v2 crop costs from crops_pass.py.

python bench.py -> out/bench.json
"""
from __future__ import annotations

import json
import platform
import statistics
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def med(fn, n=100, warm=10):
    for _ in range(warm):
        fn()
    ts = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        ts.append((time.perf_counter() - t0) * 1000)
    return round(statistics.median(ts), 2)


def ncnn_runner(d: Path, size: int, threads: int = 4):
    import cv2
    import ncnn

    net = ncnn.Net()
    net.opt.num_threads = threads
    net.opt.use_vulkan_compute = False
    net.load_param(str(d / "model.ncnn.param"))
    net.load_model(str(d / "model.ncnn.bin"))
    inp, out = net.input_names()[0], net.output_names()[0]

    def run(img_bgr):
        h, w = img_bgr.shape[:2]
        r = size / max(h, w)
        im = cv2.resize(img_bgr, (round(w * r), round(h * r)))
        pad = np.full((size, size, 3), 114, np.uint8)
        pad[:im.shape[0], :im.shape[1]] = im
        m = ncnn.Mat.from_pixels(pad, ncnn.Mat.PixelType.PIXEL_BGR2RGB, size, size)
        m.substract_mean_normalize([], [1 / 255.0] * 3)
        ex = net.create_extractor()
        ex.input(inp, m)
        return ex.extract(out)
    return run


def main():
    import cv2

    import eval_simple as E
    clip = C.syndd_clips("test")[5]
    view = next(v for t, v in E.frames(Path(clip["video"]), 10.0) if t >= clip["s"] + 1)
    gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
    crop128 = cv2.resize(gray[100:300, 300:500], (128, 128))
    res = {"cpu": platform.processor(), "frame": list(view.shape),
           "runtime": "NCNN 4 threads (YOLO); OpenCV DNN (ONNX); laptop CPU, not a Pi", "ms": {}}
    for name, path, sz in (("det_v2d NCNN FP32 @512", C.DIST / "models/det_v2d_ir_512_ncnn_model", 512),
                           ("det_v2h NCNN FP32 @512", C.DIST / "models/det_v2h_fish_512_ncnn_model", 512),
                           ("stock YOLO26n COCO NCNN @416", C.MAIN / "models/yolo26n_coco_416_ncnn_model", 416)):
        if not Path(path, "model.ncnn.param").is_file():
            res["ms"][name] = f"NOT FOUND {path}"
            continue
        run = ncnn_runner(Path(path), sz)
        res["ms"][name] = med(lambda r=run: r(view))
    x = np.repeat((crop128.astype(np.float32) / 255)[None, None], 3, 1)
    for name, path in (("IR-4 cup model ONNX (128 crop)", C.HELD_OBJ / "ir/camsim_light/weights/best.onnx"),
                       ("eating GRU backbone ONNX (128 crop)", C.HELD_OBJ / "ir/eat_backbone_ir3.onnx"),
                       ("held_food3 ONNX (128 crop)", C.DIST / "models/held_v1/held_food3.onnx")):
        net = cv2.dnn.readNetFromONNX(str(path))

        def fwd(n=net):
            n.setInput(x)
            n.forward()
        res["ms"][name] = med(fwd)
    z = np.load(C.CACHE / "syndd" / f"{clip['stem']}.npz")
    res["frame_pass_ms_per_frame_mean"] = dict(zip([str(k) for k in z["ms_keys"]],
                                                   [round(float(v), 2) for v in z["ms_per_frame"]]))
    cz = np.load(C.CACHE / "crops" / "syndd_test.npz")
    res["crops_pass_ms_per_crop_mean"] = dict(zip(["action", "ear_r", "ear_l", "lap"],
                                                  [round(float(v), 2) for v in cz["ms"]]))
    C.OUT.mkdir(parents=True, exist_ok=True)
    (C.OUT / "bench.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
