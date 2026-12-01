"""Webcam Pi: the laptop webcam runs the real face model, and its output drives the real fusion
code on the Pi's endpoints. The sim then reacts to your own eyes, with no Pi and no Pi camera.

  webcam → dms_face FacePipeline → (face, eyes closed, drowsy, looking away) → FakePi (dms_fusion)
         → :8090/alert, :8080/status   ← the sim reads these exactly as it reads the Pi

Needs the face venv (mediapipe), not the CARLA venv:

  D:\\CARLA\\face-venv\\Scripts\\python.exe -m rtdms_sim.webcam_pi
  # then, in the CARLA venv:
  D:\\CARLA\\venv\\Scripts\\python.exe -m rtdms_sim.app --pi 127.0.0.1 --driver-keys

The first run calibrates (10 s eyes open looking at the road, then 3 s eyes closed) and saves the
profile in models/face/profiles/. The phone is not detected from the webcam: F2 call, F3 texting,
F7/F8 watch still come from the sim's keys. Your real eyes override F1/F4/F5/F6.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import time
from typing import Any

from .fake_pi import FUSION_HAS_VEHICLE, FakePi, serve


def driver_changes(face_present: bool, eye_state: str, state: str | None) -> dict[str, Any]:
    """One face-pipeline frame → the fake Pi's driver fields (eye_state / state are enum values)."""
    return {
        "face": face_present,
        "eyes_closed": face_present and eye_state == "closed",
        "drowsy": state == "drowsy",
        "distracted": state == "distracted",
    }


PATTERN_BGR = {
    "none": (90, 170, 90),
    "short_beep": (60, 200, 230),
    "repeated": (40, 150, 240),
    "continuous": (40, 90, 240),
    "max": (40, 40, 230),
}


def main(argv: list[str] | None = None) -> None:
    import cv2
    from dms_face.calibration import DriverProfile
    from dms_face.camera import open_source
    from dms_face.config import Config
    from dms_face.hud import Hud
    from dms_face.paths import PACKAGE_ROOT
    from dms_face.pipeline import FacePipeline

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--camera-index", type=int, default=0)
    p.add_argument("--profile", default="webcam", help="face profile name (models/face/profiles)")
    p.add_argument("--calibrate", action="store_true", help="recalibrate even if a profile exists")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--runtime-port", type=int, default=8090)
    p.add_argument("--camera-port", type=int, default=8080)
    p.add_argument("--break-after-s", type=float, default=2 * 3600.0)
    p.add_argument("--no-window", action="store_true", help="no webcam preview window")
    a = p.parse_args(argv)

    os.chdir(PACKAGE_ROOT)  # the face code keeps models/ and profiles/ relative to models/face
    cfg = Config()
    cfg.camera.index = a.camera_index
    profile, loaded = DriverProfile.load_or_default(a.profile)
    source = open_source(cfg)
    print(f"[camera] {source.describe()}")
    with source:
        w, h = source.size
        pipeline = FacePipeline(cfg, profile, width=w, height=h)
        if a.calibrate or not loaded:
            new = face_run_calibration(source, pipeline, cfg, a.profile)
            if new is None:
                print("[profile] calibration did not complete: running uncalibrated")
            else:
                profile = new
                pipeline = FacePipeline(cfg, profile, width=w, height=h)
        else:
            print(f"[profile] {profile.describe()}")

        pi = FakePi(break_first_s=a.break_after_s)
        serve(pi, a.host, a.runtime_port, a.camera_port)
        print(
            f"webcam Pi on {a.host}: runtime :{a.runtime_port}/alert, camera"
            f" :{a.camera_port}/status | vehicle input to fusion: {FUSION_HAS_VEHICLE}"
        )
        print("q / Esc quits, c recalibrates. Start the sim: --pi 127.0.0.1 --driver-keys")
        hud = None if a.no_window else Hud(w, h)
        last_ts, last_line, t0 = None, None, time.monotonic()
        while True:
            frame, ts = source.read()
            if frame is None or ts == last_ts:
                time.sleep(0.001)
                continue
            last_ts = ts
            res = pipeline.process(frame, ts)
            rep = res.report
            pi.set_driver(
                driver_changes(
                    res.face_present, res.eye_state.value, rep.state.value if rep else None
                )
            )
            alert, camera, _ = pi.snapshot()
            line = (alert["pattern"], alert.get("emergency"), tuple(alert["reasons"]))
            if line != last_line:
                print(
                    f"{time.monotonic() - t0:6.1f}s  {alert['pattern']:<10}"
                    f" {alert.get('emergency') or '':<12} {', '.join(alert['reasons'])}"
                )
                last_line = line
            if hud is None:
                continue
            img = hud.draw(frame, res, profile, cfg)
            text = f"PI: {alert['pattern'].upper()}"
            if alert.get("emergency"):
                text += f"  {alert['emergency'].upper()}"
            closure = (camera.get("drowsiness") or {}).get("closure_ms") or 0
            if closure:
                text += f"  eyes shut {closure / 1000:.1f}s"
            color = PATTERN_BGR.get(alert["pattern"], (200, 200, 200))
            cv2.rectangle(img, (0, img.shape[0] - 34), (img.shape[1], img.shape[0]), color, -1)
            cv2.putText(
                img, text, (12, img.shape[0] - 11), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                (255, 255, 255), 2, cv2.LINE_AA,
            )  # fmt: skip
            cv2.imshow("RTDMS webcam Pi", img)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q")):
                break
            if key == ord("c"):
                new = face_run_calibration(source, pipeline, cfg, a.profile)
                if new is not None:
                    profile = new
                    pipeline = FacePipeline(cfg, profile, width=w, height=h)
    cv2.destroyAllWindows()


def face_run_calibration(source: Any, pipeline: Any, cfg: Any, name: str) -> Any:
    from dms_face.paths import PACKAGE_ROOT

    spec = importlib.util.spec_from_file_location("face_run", PACKAGE_ROOT / "run.py")
    assert spec and spec.loader
    face_run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(face_run)
    return face_run.run_calibration(source, pipeline, cfg, name, display=True)


if __name__ == "__main__":
    main()
