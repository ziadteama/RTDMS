"""Validation-only causal phone evidence. No persistence across invalid input."""

import json
from math import isfinite

import numpy as np
from texting_phone_eval import apply, load_phones
from texting_select import load
from texting_wide_data import OUT
from texting_wide_eval import evaluate


def recent(t, valid, q, half_life):
    if not isfinite(half_life) or half_life <= 0:
        raise ValueError("half life")
    prev = None
    value = 0.0
    result = []
    for now, ok, x in zip(t, valid, q, strict=True):
        if not ok or not isfinite(now) or not 0 <= x <= 1:
            prev = None
            value = 0.0
        elif prev is None or not 0 < now - prev <= 0.25:
            value = x
            prev = now
        else:
            value = max(x, value * 2 ** (-(now - prev) / half_life))
            prev = now
        result.append(value)
    return np.array(result)


def run():
    data = load("val", "large")
    phones = load_phones(data)
    rows = []
    for half in [0.4, 1.0, 2.0]:
        evidence = [
            (recent(t, valid, q, half), box)
            for (_, t, _, valid), (q, box) in zip(data, phones, strict=True)
        ]
        for scale in [0.05, 0.15, 0.3, 0.5]:
            gated = apply(data, evidence, scale)
            for high in [0.15, 0.25, 0.35]:
                for dwell in [0.39, 0.79]:
                    result = evaluate("val", gated, high, dwell)
                    result.update(scale=scale, half_life=half)
                    rows.append(result)
    (OUT / "phone-v1/memory.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    run()
