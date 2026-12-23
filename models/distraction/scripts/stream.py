#!/usr/bin/env python3
"""The distraction pipeline served to a browser: run.py for a headless Pi.

    python scripts/stream.py                          # Pi camera -> http://<pi>:8080
    python scripts/stream.py --no-rectify --roi full  # no fisheye calibration yet: whole frame
    python scripts/stream.py --video clip.mp4 --no-rectify --roi full   # test on a PC
    python scripts/stream.py --drowsiness --no-texting  # + PERCLOS drowsiness, no pose model
    python scripts/stream.py --drowsiness --hybrid --no-detect --mesh
        # v2 phone alerts (action classifier + phone checks, hybrid.py), no box detector,
        # face mesh drawn on the view
    python scripts/stream.py --drowsiness --hybrid --held --no-detect --mesh
        # + drinking: hand at the mouth + cup (held_live.py). The phone path is unchanged.
    python scripts/stream.py --drowsiness --hybrid --held --held-phone --no-detect --mesh
        # + a phone held in the hand for about 2 of the last 3 s (held_phone.py)
    python scripts/stream.py --drowsiness --hybrid --held --eating --no-detect --mesh
        # + eating, information only, never an alert (rtdms_distraction/eating_live.py)

Open http://<pi address>:8080 on any computer on the same network: the camera view with the
detector's boxes and the alert state, plus /status (JSON: fps, per-stage ms, CPU temperature,
behaviour levels). With --drowsiness the face subsystem (models/face: eye closure, blinks,
PERCLOS) runs on the same frames; the page has a Calibrate button (10 s eyes open, 3 s closed,
saved per driver in profiles/). Frames are only drawn and JPEG-encoded while a browser is
watching, so with no viewer the loop costs what a deployment pays. Events are logged like run.py
(logs/drive_*.jsonl).
"""

from __future__ import annotations

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from dataclasses import replace  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402

import cv2  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from drowsiness import parse_phone_calibration  # noqa: E402
from run import apply_overrides  # noqa: E402

from rtdms_distraction.capture import open_source  # noqa: E402
from rtdms_distraction.config import (  # noqa: E402
    load_pipeline_config,
    load_rules_config,
    resolve_path,
)
from rtdms_distraction.detector import make_detector, wide_weights  # noqa: E402
from rtdms_distraction.eventlog import EventLog  # noqa: E402
from rtdms_distraction.pipeline import DistractionPipeline  # noqa: E402
from rtdms_distraction.thermal import LoadGovernor, Pacer  # noqa: E402
from rtdms_distraction.viz import render  # noqa: E402

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>RTDMS driver monitor</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{margin:0;background:#111;color:#ddd;font:15px system-ui,sans-serif}
main{display:flex;flex-wrap:wrap;gap:16px;padding:16px}img{max-width:100%;border:1px solid #333}
#s{min-width:260px}.alert{color:#ff5a4f;font-weight:700}.warning{color:#f5b300;font-weight:700}
td{padding:2px 10px 2px 0}h1{font-size:18px;margin:0 0 8px}</style></head><body><main>
<img src="/stream.mjpg" alt="camera"><div id="s"><h1>RTDMS distraction</h1>
<button onclick="fetch('/calibrate',{method:'POST'})">
Calibrate drowsiness (10 s open, 3 s closed)</button>
<table id="t"></table></div>
</main><script>
async function tick(){try{const r=await fetch('/status');const s=await r.json();
let h=`<tr><td>fps</td><td>${s.fps}</td></tr><tr><td>face</td><td>${s.face?'yes':'NO'}</td></tr>`+
`<tr><td>baseline</td><td>${Math.round(s.baseline*100)}%</td></tr>`;
for(const [b,l] of Object.entries(s.levels))h+=`<tr><td>${b}</td><td class="${l}">${l}</td></tr>`;
const y=s.hybrid;if(y){h+=`<tr><td>PHONE CALL</td>`+
`<td class="${y.call?'alert':''}">${y.call?'ALERT':'none'}</td></tr>`;
h+=`<tr><td>action</td><td>${y.action ?? '-'} ${y.p ?? ''}</td></tr>`+
`<tr><td>phone at ear</td><td>${y.ear ?? '-'}</td></tr>`;}
const g=s.held;if(g){h+=`<tr><td>DRINKING</td>`+
`<td class="${g.eating_drinking&&g.kind==='drinking'?'alert':''}">${g.eating_drinking&&g.kind==='drinking'?'ALERT':'none'}</td></tr>`+
`<tr><td>hand at mouth</td><td>${g.near?'yes':'no'}</td></tr>`;}
const p=s.held_phone;if(p){h+=`<tr><td>PHONE IN HAND / TEXTING</td>`+
`<td class="${p.on?'alert':''}">${p.on?'ALERT':'none'} ${p.p ?? ''}</td></tr>`;}
const e=s.eating;if(e){h+=`<tr><td>EATING (info)</td>`+
`<td class="${e.on?'warning':''}">${e.meal?'MEAL':e.on?'YES':'none'} ${e.p ?? ''}</td></tr>`;}
const d=s.drowsiness;if(d){const c=d.state==='drowsy'?'alert':(d.state==='warning'?'warning':'');
h+=`<tr><td>DROWSINESS</td><td class="${c}">${d.state.toUpperCase()}</td></tr>`+
`<tr><td>PERCLOS</td><td>${d.perclos==null?'-':Math.round(d.perclos*100)+'%'}`+
`${d.perclos_valid?'':' (warming up)'}</td></tr>`+
`<tr><td>eye openness</td><td>${d.openness ?? '-'}</td></tr>`+
`<tr><td>blinks / min</td><td>${d.blink_rate ?? '-'}</td></tr>`+
`<tr><td>calibration</td><td>${d.message || (d.calibrated?'done':'no')}</td></tr>`;}
h+=`<tr><td>CPU temp</td><td>${s.temp_c ?? '-'} &deg;C</td></tr>`;
for(const [k,v] of Object.entries(s.ms))h+=`<tr><td>${k} ms</td><td>${v}</td></tr>`;
document.getElementById('t').innerHTML=h}catch(e){}}setInterval(tick,500);tick();</script>
</body></html>"""


def cpu_temp() -> float | None:
    try:
        return round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000, 1)
    except (OSError, ValueError):
        return None


class Shared:
    """Latest result and JPEG, shared between the pipeline thread and the HTTP handlers."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.jpeg: bytes | None = None
        self.seq = 0
        self.viewers = 0
        self.status: dict = {"fps": 0, "face": False, "baseline": 0, "levels": {}, "ms": {}}
        self.running = True
        self.exit_code = 0  # non-zero when the pipeline thread died (camera missing, crash)
        self.calibrate = False  # set by POST /calibrate, consumed by the pipeline thread

        self.phone_calibration: dict | None = None  # guarded by cond
        self.calibration_error: str | None = None  # guarded by cond

    def submit_phone_calibration(self, payload: dict) -> None:
        """Validate and queue a snapshot; the latest submission wins."""
        from dms_face.calibration import DriverProfile, profile_from_phone

        profile_from_phone(payload, DriverProfile())
        with self.cond:
            self.phone_calibration = dict(payload)
            self.calibration_error = None


ROTATE = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


class NullDetector:
    """--no-detect: the phone / drink / food box detector is not run at all."""

    def detect(self, view):
        return []


def draw_mesh(frame, lm) -> None:
    """Every face-mesh point as a small dot (the view sits at the frame's top-left)."""
    h, w = frame.shape[:2]
    p = np.asarray(lm, np.float64)[:, :2].astype(int)
    for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        x, y = p[:, 0] + dx, p[:, 1] + dy
        ok = (x >= 0) & (y >= 0) & (x < w) & (y < h)
        frame[y[ok], x[ok]] = (80, 220, 120)


class Checks:
    """Calls, drinking, held phone and eating on one background thread.

    None of them needs every frame, and each run takes tens of ms, so the camera thread (eyes and
    face) never waits for them. A frame that arrives while a round is running is not checked. They
    share one thread to keep their order (each looks at the ones before it) and to leave cores free.
    """

    STUCK_S = 10.0  # a round this long is a hang: stop, so that the pipeline is started again

    def __init__(self, hybrid, held, phone, eating):
        self.hybrid, self.held, self.phone, self.eating = hybrid, held, phone, eating
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="checks")
        self.job, self.since = None, 0.0
        self.last = (None, None, None)  # newest finished (calls, drinking, held phone)

    def feed(self, t: float, res, load) -> tuple:
        """Newest finished answers; hands this frame over when the last round is done."""
        if self.hybrid is None and self.held is None and self.phone is None:
            return self.last
        if self.job is not None and not self.job.done():
            if time.monotonic() - self.since > self.STUCK_S:
                raise RuntimeError("the phone and drinking checks hang")
            return self.last
        if self.job is not None:
            self.last = self.job.result()  # an error in a check stops the pipeline, as before
        self.since = time.monotonic()
        self.job = self.pool.submit(self.run, t, res.view, res.face, load)
        return self.last

    def run(self, t: float, view, face, load) -> tuple:
        hy = hl = hp = None
        lm = None if face is None else face.landmarks
        v = view if view.ndim == 2 else cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
        if self.hybrid is not None:
            self.hybrid.dt = load.action_dt
            hy = self.hybrid.feed(t, v, lm)
            for a in hy.get("onsets", []):
                print(f"[event] t={t:.2f} v2 {a} ALERT", flush=True)
        if self.held is not None:
            self.held.pose_dt = load.pose_dt
            # Veto drinking if call is latched OR the ear crop already sees a phone (phone at
            # cheek often tops as "drinking", so waiting for the 2 s call latch is too late).
            ear = None if hy is None else hy.get("ear")
            phone_on = bool(
                hy is not None and (
                    hy["call"] or hy["texting"]
                    or (isinstance(ear, (int, float)) and float(ear) > 0.5)
                )
            )
            hl = self.held.feed(t, v, lm, None if face is None else face.pitch_deg, phone_on,
                                **({} if hy is None else {"p_drinking": hy.get("p_drinking")}))
            for a in hl["onsets"]:
                print(f"[event] t={t:.2f} {a} ALERT", flush=True)
            if self.eating is not None and self.held.last_pose == t:  # a fresh pose sample
                ea = self.eating.feed(t, v, lm, self.held.kp, self.held.mouth, self.held.fh,
                                      phone_on or hl["eating_drinking"])
                if ea["onset"]:
                    print(f"[event] t={t:.2f} eating (info only)", flush=True)
        if self.phone is not None:
            self.phone.dt = load.phone_dt
            was_on = self.phone.state["on"]
            hp = self.phone.feed(t, v, face is not None,
                                 self.held.kp if self.held is not None else None,
                                 hy is not None and hy["call"])
            if hp["on"] and not was_on:
                print(f"[event] t={t:.2f} phone in hand ALERT", flush=True)
        return hy, hl, hp

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)


def pipeline_loop(args, shared: Shared) -> None:
    pcfg = load_pipeline_config(args.config, args.profile)
    rcfg = load_rules_config(args.rules)
    apply_overrides(pcfg, args)
    if args.no_texting:  # no head-down texting rule -> no pose model
        rcfg.simple.texting = False
    c = pcfg.capture
    src = open_source(c.width, c.height, c.fps, video=args.video, flip=c.flip_horizontal,
                      realtime=args.video is not None)
    src.start()
    size = src.size[::-1] if args.rotate in (90, 270) else src.size
    pipe = DistractionPipeline(pcfg, rcfg, size,
                               detector=NullDetector() if args.no_detect else None)
    log = EventLog(resolve_path(pcfg.eventlog.dir), pcfg.eventlog.per_frame)
    log.session(source=src.describe(), driver_side=pcfg.driver_side,
                rectified=pipe.roi.rectified, roi=pipe.roi.rect,
                detector=f"{pcfg.detector.backend}:{pcfg.detector.weights}",
                facemesh=pcfg.facemesh.backend, hands=pcfg.hands.source)
    drowsy = None
    if args.drowsiness:
        from drowsiness import Drowsiness

        drowsy = Drowsiness(pipe.roi.out_w, pipe.roi.out_h,
                            str(resolve_path(pcfg.facemesh.model_path)), args.face_backend,
                            args.face_profile, str(resolve_path("profiles")))
    hybrid = None
    if args.hybrid:
        from hybrid import Hybrid

        hybrid = Hybrid(resolve_path(args.hybrid_models))
    held = None
    if args.held:
        from held_live import HeldLive

        held = HeldLive(resolve_path(args.held_models),
                        wide_weights(pcfg.pose.weights, pipe.roi.out_w, pipe.roi.out_h))
    phone = None
    if args.held_phone:
        from rtdms_distraction.held_phone import HeldPhone

        # One thread: nothing waits for it, and two cost 30 % more CPU time per check.
        cfg = replace(pcfg.detector, num_threads=1,
                      weights=wide_weights(pcfg.detector.weights, pipe.roi.out_w, pipe.roi.out_h))
        try:
            phone = HeldPhone(make_detector(cfg))
        except (FileNotFoundError, ImportError) as e:  # the eyes matter more than this check
            print(f"[stream] held phone disabled: {e}", file=sys.stderr, flush=True)
    eating = None
    if args.eating:
        try:
            from rtdms_distraction.eating_live import EatingLive
            from rtdms_distraction.eating_model import load_judge

            eating = EatingLive(load_judge(resolve_path(args.eating_models)))
        except Exception as e:  # noqa: BLE001 - information only: never a reason to stop
            print(f"[stream] eating disabled: {e}", file=sys.stderr, flush=True)
    det_name = "off" if args.no_detect else pcfg.detector.weights
    print(f"[stream] {src.describe()} -> view {pipe.roi.out_w}x{pipe.roi.out_h}; "
          f"detector {det_name}; v2 phone {'on' if hybrid else 'off'}; "
          f"drowsiness {'on' if drowsy else 'off'}; drinking {'on' if held else 'off'}; "
          f"held phone {'on' if phone else 'off'}; "
          f"eating {'on' if eating else 'off'}; "
          f"texting rule {'on' if rcfg.simple.texting else 'off'}; log {log.path}", flush=True)
    n, fps, t0, last_enc = 0, 0.0, time.perf_counter(), 0.0
    checks = Checks(hybrid, held, phone, eating)
    governor, pacer = LoadGovernor(), Pacer()
    load = governor.update(cpu_temp())
    try:
        while shared.running:
            gray, t = src.read()
            if gray is None:
                if args.video and args.loop:
                    src.stop()
                    src = open_source(c.width, c.height, c.fps, video=args.video, realtime=True)
                    src.start()
                    continue
                break
            if args.max_fps and not pacer.take(t, min(args.max_fps, load.max_fps)):
                continue
            if args.rotate:
                gray = cv2.rotate(gray, ROTATE[args.rotate])
            res = pipe.process(gray, t)
            n += 1
            temp = cpu_temp() if n % 30 == 0 else shared.status.get("temp_c")
            was, load = load, governor.update(temp)
            if load is not was:
                print(f"[stream] load {was.name} -> {load.name} at {temp} C", flush=True)
            dz = None
            if drowsy is not None:
                if shared.calibrate:
                    shared.calibrate = False
                    drowsy.start_calibration()
                with shared.cond:
                    payload = shared.phone_calibration
                    error = shared.calibration_error
                    shared.phone_calibration = None
                    shared.calibration_error = None
                if payload is not None:
                    drowsy.apply_phone_calibration(payload)
                elif error is not None:
                    drowsy.message = f"calibration failed: {error}"
                dz = drowsy.feed(t, res.face.landmarks if res.face is not None else None)
            hy, hl, hp = checks.feed(t, res, load)
            if n % 15 == 0:
                now = time.perf_counter()
                fps, t0 = 15 / (now - t0), now
            for e in log.update(t, res.behaviours):
                print(f"[event] t={e['t']:.2f} {e['event']} {e['behaviour']} "
                      f"{e.get('level', e.get('peak_level', ''))}", flush=True)
            status = {"fps": round(fps, 1), "face": res.face is not None,
                      "baseline": res.baseline["progress"],
                      "levels": {b: s["level"] for b, s in res.behaviours.items()},
                      "ms": {k: round(v, 1) for k, v in res.timings_ms.items()},
                      "temp_c": temp, "load": load.name}
            if dz is not None:
                status["drowsiness"] = dz
                status["ms"]["drowsiness"] = dz["ms"]
            if args.no_detect:  # the release box rules have no input: hide them
                status["levels"] = {}
                res.behaviours = {}
                phone_alert = hy is not None and (hy["call"] or hy["texting"])
                held_alert = hl is not None and hl["eating_drinking"]
                res.level = "alert" if phone_alert or held_alert or (hp and hp["on"]) else "none"
                status["ms"].pop("detect", None)
            if hy is not None:
                status["hybrid"] = {k: v for k, v in hy.items() if k not in ("onsets", "ms")}
                status["ms"]["v2_phone"] = hy["ms"]
            if hl is not None:
                status["held"] = {k: v for k, v in hl.items() if k not in ("onsets", "ms")}
                status["ms"]["held"] = hl["ms"]
            if hp is not None:
                status["held_phone"] = {"on": hp["on"], "p": hp["p"]}
                status["ms"]["held_phone"] = hp["ms"]
            if eating is not None:
                status["eating"] = {k: eating.state[k] for k in ("on", "meal", "p", "near")}
                status["ms"]["eating"] = eating.state["ms"]
            jpeg = None
            now = time.perf_counter()
            if shared.viewers and now - last_enc >= 1.0 / min(args.stream_fps, load.stream_fps):
                last_enc = now
                info, banner = [], None
                if dz is not None:
                    pct = "-" if dz["perclos"] is None else f"{dz['perclos'] * 100:.0f}%"
                    eyes = "-" if dz["openness"] is None else dz["openness"]
                    rate = "-" if dz["blink_rate"] is None else dz["blink_rate"]
                    info = [f"DROWSINESS: {dz['state'].upper()}  PERCLOS {pct}",
                            f"eyes {eyes}  blinks/min {rate}"]
                    if drowsy.banner:
                        banner = "  |  ".join(drowsy.banner)
                    elif not dz["calibrated"]:
                        info.append("drowsiness not calibrated")
                if hy is not None:
                    alerts = [n for k, n in (("call", "PHONE CALL"), ("texting", "TEXTING"))
                              if hy[k]]
                    info.append("PHONE: " + (" + ".join(alerts) + " ALERT" if alerts else "none"))
                    info.append(f"action {hy['action'] or '-'} {hy['p'] or ''}  "
                                f"ear {hy['ear'] if hy['ear'] is not None else '-'}  "
                                f"lap {hy['lap'] if hy['lap'] is not None else '-'}")
                    if alerts:
                        banner = (banner + "  |  " if banner else "") +                             " + ".join(alerts) + " ALERT"
                if hl is not None:
                    obj = "-" if hl["object"] is None else hl["object"]
                    alert = f"{hl['kind'].upper()} ALERT" if hl["eating_drinking"] else "none"
                    info.append(f"DRINKING: {alert}  hand at mouth "
                                f"{'yes' if hl['near'] else 'no'}  object {obj} {hl['seen'] or ''}")
                    if hl["eating_drinking"]:
                        banner = (banner + "  |  " if banner else "") + alert
                if hp is not None:
                    info.append(f"PHONE IN HAND: {'ALERT' if hp['on'] else 'none'}  "
                                f"{'-' if hp['p'] is None else hp['p']}")
                    if hp["on"]:
                        banner = (banner + "  |  " if banner else "") + "PHONE IN HAND ALERT"
                frame = render(res, fps, rcfg.phone_in_hand.holder_zones, debug=args.debug,
                               info=None if args.no_panel else info, banner=banner,
                               panel=not args.no_panel)
                if args.mesh and res.face is not None:
                    draw_mesh(frame, res.face.landmarks)
                if hybrid is not None:
                    hybrid.draw(frame)
                if held is not None:
                    held.draw(frame)
                if phone is not None:
                    phone.draw(frame)
                if frame.shape[1] > args.max_width:
                    s = args.max_width / frame.shape[1]
                    frame = cv2.resize(frame, (args.max_width, round(frame.shape[0] * s)),
                                       interpolation=cv2.INTER_AREA)
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, args.jpeg_quality])
                jpeg = buf.tobytes() if ok else None
            with shared.cond:
                shared.status = status
                if jpeg is not None:
                    shared.jpeg, shared.seq = jpeg, shared.seq + 1
                    shared.cond.notify_all()
    finally:
        shared.running = False
        src.stop()
        checks.close()
        if eating is not None:
            eating.close()
        with shared.cond:
            shared.cond.notify_all()
        print(f"[stream] stopped after {n} frames; events in {log.path}", flush=True)


def pipeline_worker(args, shared: Shared) -> None:
    """pipeline_loop in the worker thread: any failure (no camera, no frames in 5 s, a crash)
    is logged and turned into a non-zero process exit, so systemd backs off instead of the
    process lingering with a dead pipeline."""
    try:
        pipeline_loop(args, shared)
    except Exception as e:  # noqa: BLE001
        print(f"[stream] FATAL: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        shared.exit_code = 1
    finally:
        shared.running = False


def make_handler(shared: Shared):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep the console for events
            pass

        def _send(self, body: bytes, ctype: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):  # noqa: N802 (http.server API)
            if self.path.startswith("/calibrate"):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 0:
                        raise ValueError("invalid Content-Length")
                    if length > 0:
                        body = self.rfile.read(min(length, 4096))
                        if length > 4096:
                            raise ValueError("calibration body too large")
                        shared.submit_phone_calibration(parse_phone_calibration(body))
                    else:
                        shared.calibrate = True
                except ValueError as e:
                    reason = str(e)
                    with shared.cond:
                        shared.calibration_error = reason
                    self._send(json.dumps({"ok": False, "error": reason}).encode(),
                               "application/json", 400)
                    return
                self._send(b'{"ok": true}', "application/json")
            else:
                self.send_error(404)

        def do_GET(self):  # noqa: N802 (http.server API)
            if self.path in ("/", "/index.html"):
                self._send(PAGE.encode(), "text/html; charset=utf-8")
            elif self.path.startswith("/status"):
                with shared.cond:
                    body = json.dumps(shared.status).encode()
                self._send(body, "application/json")
            elif self.path.startswith("/stream.mjpg"):
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with shared.cond:
                    shared.viewers += 1
                seq = -1
                try:
                    while shared.running:
                        with shared.cond:
                            shared.cond.wait_for(
                                lambda last=seq: shared.seq != last or not shared.running,
                                timeout=2.0)
                            jpeg, seq = shared.jpeg, shared.seq
                        if jpeg is None:
                            continue
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
                finally:
                    with shared.cond:
                        shared.viewers -= 1
            else:
                self.send_error(404)

    return Handler


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--host", default="::", help="address to listen on (:: = every IPv4 + IPv6)")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--config", help="pipeline.yaml (default configs/pipeline.yaml)")
    p.add_argument("--profile", help="configs/profiles/<name>.yaml merged over the config (e.g. pi)")
    p.add_argument("--rules", help="rules.yaml (default configs/rules.yaml)")
    p.add_argument("--video", help="video file instead of the camera (testing)")
    p.add_argument("--loop", action="store_true", help="restart the video at its end")
    p.add_argument("--no-rectify", action="store_true", help="no fisheye calibration: plain crop")
    p.add_argument("--roi", help="x,y,w,h in raw pixels, or 'full'")
    p.add_argument("--driver-side", choices=["right", "left"])
    p.add_argument("--weights", help="override detector.weights (e.g. the INT8 model)")
    p.add_argument("--detect-every", type=int, help="run the detector every Nth frame")
    p.add_argument("--max-fps", type=float,
                   help="process at most this many camera frames per second (less when hot)")
    p.add_argument("--debug", action="store_true", help="draw face mesh, zones and timings")
    p.add_argument("--no-panel", action="store_true",
                   help="omit the right-hand debug status column (presentation / dashboard)")
    p.add_argument("--stream-fps", type=float, default=10.0, help="max frames sent per second")
    p.add_argument("--max-width", type=int, default=640, help="downscale the stream to this")
    p.add_argument("--jpeg-quality", type=int, default=70)
    p.add_argument("--log-dir", help="override eventlog.dir")
    p.add_argument("--drowsiness", action="store_true",
                   help="also run the face subsystem's drowsiness / PERCLOS on the same frames")
    p.add_argument("--face-backend", choices=["litert", "mediapipe"], default="litert",
                   help="landmarker for --drowsiness (litert on the Pi)")
    p.add_argument("--face-profile", default="default", help="drowsiness calibration profile name")
    p.add_argument("--no-texting", action="store_true",
                   help="drop the head-down texting rule (and with it the pose model)")
    p.add_argument("--hybrid", action="store_true",
                   help="v2 phone alerts: action classifier + ear / lap phone checks (hybrid.py)")
    p.add_argument("--hybrid-models", default="models/action_v2",
                   help="folder with the three INT8 NCNN classifiers for --hybrid")
    p.add_argument("--held", action="store_true",
                   help="drinking: hand at the mouth + cup in hand (held_live.py); phone path unchanged")
    p.add_argument("--held-models", default="models/held_v1",
                   help="folder with the cup model, held_params.json, mouth_fit.json")
    p.add_argument("--held-phone", action="store_true",
                   help="phone held in the hand: the box detector at up to 2.5 Hz, 5 s window "
                        "(held_phone.py); works with --no-detect")
    p.add_argument("--eating", action="store_true",
                   help="eating: information only, never raises an alert; needs --held")
    p.add_argument("--eating-models", default="models/eating_v1",
                   help="folder with the model for --eating")
    p.add_argument("--no-detect", action="store_true",
                   help="do not run the phone / drink / food box detector at all")
    p.add_argument("--mesh", action="store_true", help="draw every face-mesh point on the view")
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0,
                   help="rotate camera frames clockwise first (camera mounted upside down: 180)")
    a = p.parse_args(argv)
    if a.eating and not a.held:
        p.error("--eating needs --held")
    # fields apply_overrides (run.py) expects
    a.detector_backend = a.hands = None
    a.per_frame_log = False
    return a


class DualStackServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        import socket

        if ":" in self.server_address[0]:
            self.address_family = socket.AF_INET6
            self.socket = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def main(argv=None) -> int:
    args = parse_args(argv)
    shared = Shared()
    worker = threading.Thread(target=pipeline_worker, args=(args, shared), daemon=True)
    worker.start()
    srv = DualStackServer((args.host, args.port), make_handler(shared))
    print(f"[stream] open http://<this machine>:{args.port}  (Ctrl-C to stop)", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while worker.is_alive():
            worker.join(0.5)
    except KeyboardInterrupt:
        pass
    shared.running = False
    srv.shutdown()
    worker.join(5)
    return shared.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
