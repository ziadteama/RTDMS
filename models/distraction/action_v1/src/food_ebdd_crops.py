"""Hand-at-mouth crops from EBDD (real drivers eating visible snacks), with the LIVE geometry.

Per video, ~10 frames/s: YOLO26n-pose (320) wrists/elbows + MediaPipe face mesh mouth (pose-mouth
fallback when the mesh is lost, <= 1 s hold) -> hand point within K = 1.25 face heights of the
mouth -> 128 px gray stretched crop (held_runtime.square_cover), exactly what the Pi model sees.

Labels from the video: *_EATING -> food; CELL_PHONE / TEXT / UNATTENTIVE / ATTENTIVE -> empty_hand
(hand at the mouth without food: phone at the ear, chin on hand, ...). Driver-disjoint split:
TEST drivers are never trained on.

python food_ebdd_crops.py  -> _held_data/food/ebdd/<split>/<label>/<video>_<frame>.jpg + manifest.csv
"""

import csv
import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from held_runtime import K, hand_geometry, pose_mouth, square_cover  # noqa: E402

DIST = HERE.parents[1]
SRC = Path("D:/rtdms-data/raw/ebdd/x/EBDD_Video_Database")
OUT = HERE.parent / "_held_data/food/ebdd"
FIT = json.loads((DIST / "models/held_v1/mouth_fit.json").read_text())
TEST = {"AKKAS", "EHSAN", "RIPON", "TASHRIF"}  # held out: eating test drivers
STEP = 3  # every 3rd frame of 30 fps -> 10 per second, like the Pi


def main():
    pose = YOLO(str(DIST / "models/yolo26n-pose.pt"))
    base = mp.tasks.BaseOptions(model_asset_path=str(DIST.parent / "face/models/face_landmarker.task"))
    mesh = mp.tasks.vision.FaceLandmarker.create_from_options(
        mp.tasks.vision.FaceLandmarkerOptions(base_options=base, num_faces=1))
    rows = []
    for video in sorted(SRC.rglob("*.mp4")):
        driver, kind = video.stem.split("_", 1)
        label = "food" if kind == "EATING" else "empty_hand"
        split = "test" if driver in TEST else "train"
        cap = cv2.VideoCapture(str(video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        i, last_mesh, kept = -1, None, 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            i += 1
            if i % STEP:
                continue
            t = i / fps
            if frame.shape[1] > 960:  # same scale for 720p and 480p videos (Pi view is 640 wide)
                frame = cv2.resize(frame, (854, 480), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape
            res = mesh.detect(mp.Image(image_format=mp.ImageFormat.SRGB,
                                       data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
            r = pose.predict(frame, imgsz=320, verbose=False)[0]
            kp = None
            if r.keypoints is not None and len(r.keypoints):
                k = r.keypoints.data.cpu().numpy()
                kp = k[int(np.argmax(r.boxes.conf.cpu().numpy()))].astype(float)
            mouth = fh = None
            if res.face_landmarks:
                lm = np.array([(p.x * w, p.y * h) for p in res.face_landmarks[0]])
                mouth, fh = (lm[13] + lm[14]) / 2, float(np.linalg.norm(lm[10] - lm[152]))
                last_mesh = (t, mouth, fh)
            elif last_mesh is not None and t - last_mesh[0] <= 1:
                _, mouth, fh = last_mesh
            elif kp is not None:
                got = pose_mouth(kp, FIT)
                if got is not None:
                    mouth, fh = got
            if mouth is None or kp is None or not fh or fh <= 1:
                continue
            d, crop = hand_geometry(kp, np.asarray(mouth), fh)
            if d is None or d > K:
                continue
            img = square_cover(gray, *crop)
            dest = OUT / split / label / f"{video.stem}_{i:05d}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(dest), img)
            rows.append(dict(file=str(dest.relative_to(OUT)), video=video.stem, driver=driver,
                             kind=kind, label=label, split=split, t=round(t, 2), d=round(d, 3)))
            kept += 1
        print(f"[ebdd] {video.stem}: {kept} hand-at-mouth crops", flush=True)
    with open(OUT / "manifest.csv", "w", newline="", encoding="utf8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print(f"[ebdd] done: {len(rows)} crops", flush=True)


if __name__ == "__main__":
    main()
