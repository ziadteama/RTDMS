"""Replay MPD-DF drives through the live Pi HR path and export traces for the supervisor demo.

Per second of each drive: Garmin-like 1 Hz HR -> HrStream (quality, baseline, delta, trend)
-> shadow logistic (only at good quality, exactly as pi/safety.py) -> BreakReminder. A
"faults" copy injects watch-off, wrist-motion and dropout spans to show the quality gate.
Also runs EmergencyMonitor on four scripted unresponsive-driver cases. Output: one JSON file.

  ~/.venvs/mpddf/bin/python tools/sim_export.py --npz /home/teama/data/mpddf_garmin_5.npz \
      --out /path/sim.json --subjects 21,13,50,1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "models/physiology/src"), str(ROOT / "fusion/src")]

from dms_fusion.break_reminder import BreakReminder  # noqa: E402
from dms_fusion.emergency import EmergencyInputs, EmergencyMonitor  # noqa: E402
from dms_physiology.garmin_rr import Arrival, RrFrame, RrPacket  # noqa: E402
from dms_physiology.hr_stream import HrStream  # noqa: E402
from dms_physiology.model import LogisticModel  # noqa: E402

MODEL = ROOT / "models/physiology/models/hr_shadow_mpddf_v1.json"
Q = {"good": 0, "degraded": 1, "bad": 2}
# (start_s, end_s, kind): kinds are applied to the packet the watch would send.
FAULTS = [(1200, 1290, "off"), (2700, 2740, "motion"), (4200, 4320, "dropout")]


def fault_at(sec: int) -> str | None:
    return next((k for a, b, k in FAULTS if a <= sec < b), None)


def replay(hr: np.ndarray, labels: np.ndarray, model: LogisticModel, faults: bool) -> dict:
    stream, reminder = HrStream(), BreakReminder()
    out: dict[str, list] = {k: [] for k in ("hr", "q", "base", "delta", "trend", "p", "brk")}
    rng = np.random.default_rng(7)
    t0 = 1000.0
    for sec, bpm in enumerate(hr.tolist()):
        kind = fault_at(sec) if faults else None
        contact, motion, value = True, 20, (int(bpm) if bpm > 0 else None)
        if kind == "off":
            contact, value = False, None
        elif kind == "motion":
            motion = 220
        elif kind == "dropout" and rng.random() < 0.6:
            value = None
        t = t0 + sec + 1
        packet = RrPacket(seq=sec % 65536, watch_ms=(sec + 1) * 1000, hr_bpm=value, rr_ms=(),
                          version=2, contact=contact, motion=motion)
        stream.add(RrFrame(packet, t, t, Arrival.NEW, 0, False, 1), t)
        s = stream.snapshot(t)
        p = None
        if s.quality == "good" and s.hr_delta_bpm is not None and s.hr_trend_bpm_per_10min is not None:
            p = model.probability({"hr_delta_bpm": s.hr_delta_bpm,
                                   "hr_trend_bpm_per_10min": s.hr_trend_bpm_per_10min})
        out["hr"].append(s.hr_bpm if s.age_s is not None and s.age_s <= 5 else None)
        out["q"].append(Q[s.quality])
        out["base"].append(None if s.hr_baseline_bpm is None else round(s.hr_baseline_bpm, 1))
        out["delta"].append(None if s.hr_delta_bpm is None else round(s.hr_delta_bpm, 1))
        out["trend"].append(None if s.hr_trend_bpm_per_10min is None
                            else round(s.hr_trend_bpm_per_10min, 1))
        out["p"].append(None if p is None else round(p, 2))
        out["brk"].append(int(reminder.due(t, True)))
    out["label"] = labels.astype(int).tolist()
    return out


def auroc(scores: list, labels: list) -> float | None:
    pairs = [(s, 1 if y >= 2 else 0) for s, y in zip(scores, labels, strict=True)
             if s is not None and y in (0, 2, 3, 4)]
    pos = [s for s, y in pairs if y]
    neg = [s for s, y in pairs if not y]
    if not pos or not neg:
        return None
    ranks = np.argsort(np.argsort([s for s, _ in pairs])) + 1
    r_pos = sum(r for r, (_, y) in zip(ranks, pairs, strict=True) if y)
    return round(float((r_pos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 3)


def stats(run: dict) -> dict:
    n = len(run["q"])
    t = list(range(n))
    first = next((i for i, y in enumerate(run["label"]) if 2 <= y <= 4), None)
    alarm = next((i for i, p in enumerate(run["p"]) if p is not None and p >= 0.7), None)
    return {"good_pct": round(100 * run["q"].count(0) / n, 1),
            "auroc_hr": auroc(run["p"], run["label"]),
            "auroc_time": auroc(t, run["label"]),  # elapsed time as the score
            "first_drowsy_s": first, "first_shadow_alarm_s": alarm}


def emergency_cases() -> list[dict]:
    cases = [
        ("Watch worn, normal HR (64 bpm)", dict(worn=True, hr_bpm=64, hr_quality="good"), None),
        ("Watch worn, HR collapses to 34 bpm", dict(worn=True, hr_bpm=34, hr_quality="good"), None),
        ("No watch (camera only)", dict(worn=None, hr_bpm=None, hr_quality=None), None),
        ("Watch worn, driver presses 'I'm OK' at 15 s", dict(worn=True, hr_bpm=66,
                                                            hr_quality="good"), 15.0),
    ]
    out = []
    for name, kw, ack_at in cases:
        mon, stages, t = EmergencyMonitor(), [], 0.0
        while t <= 40.0:
            closure = None if t < 2.0 else (t - 2.0) * 1000  # eyes shut from t = 2 s
            ack = ack_at is not None and ack_at <= t < ack_at + 0.5
            stages.append(mon.update(t, EmergencyInputs(closure_ms=closure if t >= 2 else 0.0,
                                                        ack=ack, **kw)).stage.value)
            t = round(t + 0.1, 1)
        out.append({"name": name, "ack_at": ack_at, "dt": 0.1, "stages": stages})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--subjects", default="")
    ap.add_argument("--survey", action="store_true", help="print per-subject stats only")
    a = ap.parse_args()
    d = np.load(a.npz)
    model = LogisticModel.from_json_file(MODEL)
    subjects = ([int(s) for s in a.subjects.split(",")] if a.subjects
                else [int(s) for s in d["subjects"]])
    drives = []
    for sid in subjects:
        hr, lab = d[f"s{sid:02d}_hr"], d[f"s{sid:02d}_labels"]
        clean = replay(hr, lab, model, faults=False)
        st = stats(clean)
        print(f"S{sid:02d} {len(hr)/60:.0f} min {st}", flush=True)
        if a.survey:
            continue
        drives.append({"id": sid, "clean": clean, "faults": replay(hr, lab, model, True),
                       "stats": st})
    if a.survey:
        return
    meta = json.loads(MODEL.read_text())
    a.out.write_text(json.dumps({
        "drives": drives, "faults": FAULTS, "emergency": emergency_cases(),
        "model": {"intercept": meta["intercept"], "coefficients": meta["coefficients"],
                  "means": meta["means"], "scales": meta["scales"],
                  "threshold": meta["threshold"], "subjects": meta["subjects"],
                  "validation": {k: {"mean_auroc": v["mean_auroc"],
                                     "per_subject": v["per_subject_auroc"]}
                                 for k, v in meta["validation"].items() if k in ("hr", "time")}},
    }, separators=(",", ":")))
    print(f"wrote {a.out} ({a.out.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
