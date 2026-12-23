"""Laptop val replay of a local YOLO phone teacher. Persist scores and boxes only."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue

import cv2
import numpy as np
from texting_smooth import model_digest
from texting_wide_data import OUT, SOURCE, records

HEIGHT, WIDTH = 480, 640
FRAME = HEIGHT * WIDTH
CROP = "crop=1408:1056:512:0,scale=640:480:flags=area,format=gray"
Y0, X0, X1 = 177 * HEIGHT // 192, 100 * WIDTH // 256, 240 * WIDTH // 256
CONF, MAX_DET = 0.01, 5
VARIANT = re.compile(r"phone-[A-Za-z0-9][A-Za-z0-9._-]*\Z")
GPU = threading.Lock()


def clean(x):
    x[..., Y0:HEIGHT, X0:X1] = 112
    return x


def safe_variant(name):
    if not VARIANT.fullmatch(str(name)):
        raise ValueError("variant")
    return str(name)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def expected_t(i, video, root):
    folder = Path(root) / "large"
    digest = model_digest(folder)
    with np.load(folder / f"val-{i}-{digest[:16]}.npz") as scored:
        if scored["source"].item() != video["file"]:
            raise ValueError("source")
        t = np.asarray(scored["t"]).copy()
    if not len(t):
        raise ValueError("time")
    return t


def settings_blob(class_id, size, batch, variant):
    return json.dumps(
        dict(
            class_id=int(class_id),
            size=int(size),
            batch=int(batch),
            conf=CONF,
            max_det=MAX_DET,
            variant=variant,
            fps=5,
            width=WIDTH,
            height=HEIGHT,
        ),
        sort_keys=True,
    )


def cache_hit(path, video, t, digest, settings):
    if not path.exists():
        return False
    with np.load(path) as saved:
        same = (
            saved["source"].item() == video["file"]
            and np.array_equal(saved["t"], t)
            and str(saved["weights"].item()) == digest
            and str(saved["settings"].item()) == settings
            and saved["phone"].shape == (len(t),)
            and saved["box"].shape == (len(t), 4)
        )
    if not same:
        raise ValueError("cache drift")
    return True


def ffmpeg_cmd(source):
    return [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-nostdin",
        "-xerror",
        "-threads",
        "4",
        "-i",
        str(source),
        "-filter_threads",
        "1",
        "-vf",
        "fps=5," + CROP + ",showinfo",
        "-fps_mode",
        "passthrough",
        "-an",
        "-f",
        "rawvideo",
        "pipe:1",
    ]


def parse_times(blob):
    return np.array([float(s) for s in re.findall(rb"pts_time:([\d.]+)", blob)])


class Decode:
    def __init__(self, video, chunk):
        self.video, self.chunk, self.t = video, max(1, int(chunk)), None

    def __iter__(self):
        file = SOURCE / self.video["file"]
        if file.stat().st_size != self.video["bytes"]:
            raise ValueError("source changed")
        n = 0
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "showinfo.log"
            with log.open("wb") as err:
                proc = subprocess.Popen(ffmpeg_cmd(file), stdout=subprocess.PIPE, stderr=err)
                try:
                    while True:
                        buf = proc.stdout.read(FRAME * self.chunk)
                        if not buf:
                            break
                        if len(buf) % FRAME:
                            raise ValueError("truncated frame")
                        frames = np.frombuffer(buf, np.uint8).reshape(-1, HEIGHT, WIDTH).copy()
                        n += len(frames)
                        yield clean(frames)
                finally:
                    if proc.stdout:
                        proc.stdout.close()
                    code = proc.wait()
            times = parse_times(log.read_bytes())
        if code:
            raise ValueError("ffmpeg")
        if (
            not n
            or n != len(times)
            or (len(times) > 1 and np.max(np.abs(np.diff(times) - 0.2)) > 1e-4)
        ):
            raise ValueError("bad replay clock")
        self.t = times


def produce(video, batch, q):
    try:
        decoded = Decode(video, batch)
        for frames in decoded:
            q.put(frames)
        q.put(("ok", decoded.t))
    except Exception as exc:
        q.put(("err", exc))


def _numpy(value):
    return np.asarray(value.cpu().numpy() if hasattr(value, "cpu") else value)


def best(result):
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return 0.0, np.zeros(4, np.float32)
    conf, xyxy = _numpy(boxes.conf).astype(float), _numpy(boxes.xyxy).astype(np.float32)
    i = int(np.argmax(conf))
    scale = np.array([WIDTH, HEIGHT, WIDTH, HEIGHT], np.float32)
    return float(conf[i]), (xyxy[i] / scale).astype(np.float32)


def load_model(weights):
    path = Path(weights)
    if not path.is_file() or path.suffix.lower() != ".pt":
        raise ValueError("weights")
    from ultralytics import YOLO

    return YOLO(str(path))


def predict_chunk(model, frames, class_id, size):
    images = [cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) for frame in frames]
    with GPU:
        results = model.predict(
            images,
            imgsz=size,
            conf=CONF,
            classes=[int(class_id)],
            max_det=MAX_DET,
            save=False,
            verbose=False,
            device=0,
        )
    phone, box = np.zeros(len(frames), np.float32), np.zeros((len(frames), 4), np.float32)
    for i, result in enumerate(results):
        phone[i], box[i] = best(result)
    return phone, box


def save_atomic(path, source, t, phone, box, digest, settings):
    path = Path(path)
    part = path.with_suffix(".part")
    with part.open("wb") as handle:
        np.savez(
            handle,
            source=source,
            t=t,
            phone=np.asarray(phone, np.float32),
            box=np.asarray(box, np.float32),
            weights=digest,
            settings=settings,
        )
    part.replace(path)


def infer_queue(model, q, class_id, size):
    phones, boxes = [], []
    while True:
        item = q.get()
        if isinstance(item, tuple):
            kind, payload = item
            if kind == "err":
                raise payload
            return phones, boxes, payload
        phone, box = predict_chunk(model, item, class_id, size)
        phones.append(phone)
        boxes.append(box)


def pending_jobs(videos, root, folder, digest, blob):
    jobs, total = [], len(videos)
    for i, video in enumerate(videos):
        t = expected_t(i, video, root)
        path = folder / f"val-{i}.npz"
        if cache_hit(path, video, t, digest, blob):
            print("val", i + 1, "/", total, len(t), flush=True)
            continue
        jobs.append((i, video, t, path))
    return jobs, total


def finish(job, q, fut, model, class_id, size, digest, blob, total):
    i, video, expect, path = job
    try:
        phones, boxes, t = infer_queue(model, q, class_id, size)
        fut.result()
    except Exception:
        while not fut.done():
            try:
                q.get(timeout=0.1)
            except Empty:
                pass
        raise
    if t is None or len(t) != len(expect) or not np.array_equal(t, expect):
        raise ValueError("time")
    phone = np.concatenate(phones) if phones else np.zeros(0, np.float32)
    box = np.concatenate(boxes) if boxes else np.zeros((0, 4), np.float32)
    if len(phone) != len(t):
        raise ValueError("count")
    save_atomic(path, video["file"], t, phone, box, digest, blob)
    print("val", i + 1, "/", total, len(t), flush=True)


def run(
    weights,
    class_id=67,
    size=640,
    batch=16,
    workers=2,
    variant="phone-v1",
    limit=None,
    root=None,
):
    root = OUT if root is None else Path(root)
    variant = safe_variant(variant)
    videos = records("val")
    videos = videos[: int(limit)] if limit is not None else videos
    digest, blob = sha256(weights), settings_blob(class_id, size, batch, variant)
    folder = root / variant
    folder.mkdir(parents=True, exist_ok=True)
    jobs, total = pending_jobs(videos, root, folder, digest, blob)
    if not jobs:
        return
    cv2.setNumThreads(1)
    model = load_model(weights)
    workers = max(1, int(workers))
    pending, left = {}, iter(jobs)

    def kick(pool):
        while len(pending) < workers:
            job = next(left, None)
            if job is None:
                return
            q = Queue(maxsize=2)
            pending[job[0]] = (q, pool.submit(produce, job[1], batch, q))

    with ThreadPoolExecutor(workers) as pool:
        kick(pool)
        for job in jobs:
            q, fut = pending.pop(job[0])
            finish(job, q, fut, model, class_id, size, digest, blob, total)
            kick(pool)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--class-id", type=int, default=67)
    parser.add_argument("--size", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--variant", default="phone-v1")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    run(args.weights, args.class_id, args.size, args.batch, args.workers, args.variant, args.limit)


if __name__ == "__main__":
    main()
