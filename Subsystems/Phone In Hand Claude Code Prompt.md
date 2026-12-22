---
title: Phone In Hand Claude Code Prompt
date: 2026-12-22
tags: [distraction, phone, texting, handoff, prompt]
---

# Prompt for Claude Code | phone in hand takeover

Copy everything below the line into Claude Code.

---

You are taking over the phone-in-hand work for RTDMS, a driver monitoring system that runs on a Raspberry Pi 5. Read these notes in the Obsidian vault `C:/Users/youss/projects/RTDMS/Subsystems/` before changing anything:

1. `Phone In Hand Session Report 2026-12-22.md`: full record of what happened, results, live demo problems and local changes.
2. `Phone In Hand Plan.md`: decisions, label sets and model comparisons.
3. `Phone In Hand Timing.md`: timing replays and the Pi NCNN check.
4. `Texting Handoff.md`: checkpoint log. Read the latest entries at the end.
5. `Agent Guide.md` and `CLAUDE.md` at the repository root `C:/Users/youss/projects/RTDMS-texting`, plus the rules in `.cursor/rules/`.

## Where things are

- Worktree: `C:/Users/youss/projects/RTDMS-texting`, branch `phone/texting-ir`, HEAD `0fa0d3a`. Many research scripts and tests are untracked.
- Code: `models/distraction/`.
- Data and outputs: `D:/rtdms-data/texting-ir-clean/`.
- Python: `models/distraction/../../.venv` for training and `../../.venv-eval` for evaluation, from `models/distraction`, with `PYTHONPATH=src;scripts;../../fusion/src;../face/src`.
- Pi: `ssh khalifa@100.113.107.122` over Tailscale. The Pi got hot and the user is letting it rest. Do not connect to it or run anything on it until the user says it is available.
- If git fails with "missing config value GIT_CONFIG_VALUE_0", remove the `GIT_CONFIG_*` environment variables in that shell.

## Goal

Detect a phone held in the driver's hand, in either hand, including calls and passive holding. A phone resting in the lap or on a mount must not count. Alert about 2–5 seconds after holding starts.

## Current results

- Shipped detector `det_v2d` on 501 blind-reviewed SynDD development frames, at threshold 0.40: accuracy 93.2%, recall 83.8%, precision 95.2%, false positives 2.1%, AUC 0.960. The Pi's NCNN FP32 and INT8 builds gave identical decisions.
- Shipped detector with a 5 s hold window, 60% of ticks above 0.25: 45 of 54 held-phone events, 5.1 false starts per hour, median delay 2.4 s. Development data only.
- On Drive&Act's camera view the same detector scores AUC 0.69–0.75.
- The whole-region classifier scored AUC 0.63 on unseen SynDD drivers and was dropped.
- SynDD texting intervals often contain no visible phone.

## State left for you

Local, uncommitted changes, not on the Pi:

- `models/distraction/src/rtdms_distraction/simple_rules.py`: `phone_at_hand` makes a phone count only when a visible wrist is next to it, when keypoints exist.
- `models/distraction/scripts/stream.py`: uses the drinking check's pose wrists to clear phone alerts away from the hands.
- `models/distraction/scripts/held_live.py`: drinking needs P(cup) at least the threshold and above P(food).
- `models/distraction/tests/test_simple_rules.py`: new tests.

The user asked that the phone-at-ear model only have its lip rule removed. Local `scripts/hybrid.py` already uses `use_talk=False`. Do not change anything else in the call logic.

## What to do

1. Inspect the uncommitted changes with `git status` and `git diff`. Confirm they match the description above.
2. The wrist requirement conflicts with an earlier user instruction: skeleton tracking is supporting evidence, and the wrist or fingers must never be required. Ask the user which rule applies before keeping or changing it.
3. Investigate the four failing tests in `models/distraction/tests/test_demo_fixes.py`, which fail with `AttributeError` at `scripts/hybrid.py` line 120. Determine whether the failure existed before these changes.
4. Run the relevant tests and ruff:
   - `python -m pytest -q tests/test_simple_rules.py tests/test_call_ear_majority.py tests/test_demo_fixes.py`
   - ruff on the changed files.
5. Compare the local and Pi copies of `scripts/hybrid.py` when the Pi is available. The local copy says texting is removed; the Pi copy described the texting rule.
6. When the user allows the Pi, check which services are running. The last known state had `rtdms-pi-user` stopped for the demo. Restore it if the user wants the normal runtime:
   `pkill -f 'scripts/[s]tream.py'; systemctl --user start rtdms-pi-user`
   Do not include that `pkill` pattern in the same command that starts `stream.py`.
7. Watch the Pi temperature. It reached about 82.6 °C with all models running.
8. Record progress in `Texting Handoff.md`, using Obsidian links.

## Constraints

- No commits unless the user asks.
- No new recordings, uploads or data sharing.
- Do not open the consumed SynDD test split. Its lock file is `D:/rtdms-data/texting-ir-clean/syndd-wide/lock.json`.
- Fusion owns alert decisions. Invalid input gives false or null.
- Keep the face model at 15 fps or more on the Pi, with all models running.
- Pickle weights only with `torch.load(weights_only=True)`.
- Follow the zone branching rules. Do not mix zones in one change.

Start by reporting what you found in the local changes and the failing tests, and ask the user about the wrist requirement.
