"""Part 3, heart-rate ACCURACY: the Pi physiology service (models/physiology, read-only) replayed on
every BIDMC record on disk (PhysioNet BIDMC PPG and Respiration, 53 ICU patients x 8 min, finger
PPG @125 Hz, reference HR from the ECG monitor), downloaded 13 Dec 2026 to D:/rtdms-data/bidmc.

Same replay as models/physiology/tools/validate_bidmc.py (which the repo ran on record 01 only).
Per quality-gated output: |estimated HR - ECG HR| at the window end. Target: error <= 3 bpm.
Outputs whose reference HR is missing (NaN) are skipped.
'Confusion' for a regression: each output is a pass (<= 3 bpm) or a fail; plus outputs the
quality gate withheld (UNAVAILABLE), which is the designed behaviour on bad signal.

python bidmc_eval.py -> out/bidmc.json
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
PHYS = HERE.parents[3] / "physiology"
sys.path.insert(0, str(PHYS / "src"))
sys.path.insert(0, str(PHYS / "tools"))
import validate_bidmc as V  # noqa: E402

DATA = Path("D:/rtdms-data/bidmc")


async def one(rec):
    sig, num = DATA / f"bidmc_{rec:02d}_Signals.csv", DATA / f"bidmc_{rec:02d}_Numerics.csv"
    pleth, ref = V.load_pleth(sig), V.load_hr(num)
    sink = V.InMemorySink()
    await V.PhysiologyService(V.ReplaySource(V.frames_from_pleth(pleth)), sink,
                              V.RuntimeConfig(sample_rate_hz=125)).run()
    err, withheld = [], 0
    for o in sink.outputs:
        if o["state"] not in {V.STATE_VALID, V.STATE_DEGRADED} or o["mean_hr_bpm"] is None:
            withheld += 1
            continue
        sec = min(int(o["window_end_sample_index"]) // 125, len(ref) - 1)
        if np.isfinite(ref[sec]):
            err.append(abs(float(o["mean_hr_bpm"]) - ref[sec]))
    e = np.array(err)
    return dict(record=rec, outputs=len(e), withheld=withheld,
                mae_bpm=round(float(e.mean()), 3) if len(e) else None,
                p95_bpm=round(float(np.percentile(e, 95)), 3) if len(e) else None,
                within_3_bpm=int((e <= 3).sum()), over_3_bpm=int((e > 3).sum())), e


def main():
    recs = [r for r in range(1, 54) if (DATA / f"bidmc_{r:02d}_Signals.csv").exists()
            and (DATA / f"bidmc_{r:02d}_Numerics.csv").exists()]
    rows, allerr = [], []
    for r in recs:
        try:
            row, e = asyncio.run(one(r))
        except Exception as ex:  # noqa: BLE001
            rows.append(dict(record=r, error=str(ex)[:200]))
            continue
        rows.append(row)
        allerr.append(e)
    e = np.concatenate(allerr) if allerr else np.array([])
    ok = [x for x in rows if x.get("mae_bpm") is not None]
    out = dict(data=str(DATA), records_on_disk=len(recs), records_scored=len(ok),
               outputs=int(len(e)), withheld=int(sum(x.get("withheld", 0) for x in rows)),
               mae_bpm=round(float(e.mean()), 3), median_abs_err_bpm=round(float(np.median(e)), 3),
               p95_bpm=round(float(np.percentile(e, 95)), 3),
               within_3_bpm=int((e <= 3).sum()), over_3_bpm=int((e > 3).sum()),
               share_within_3_bpm=round(float((e <= 3).mean()), 3),
               records_mae_le_3=sum(x["mae_bpm"] <= 3 for x in ok),
               record_01=[x for x in rows if x["record"] == 1], per_record=rows)
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "bidmc.json").write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "per_record"})


if __name__ == "__main__":
    main()
