# AGENTS.md — rules for Codex (and any coding agent) in RTDMS / Sahi

Codex reads this file automatically. **Read `.codex/HANDOFF.md` next**: it holds where things stand and the
work queue. This file holds the rules that do not change.

## What this repo is
RTDMS is a graduation project; the product is called **Sahi**. It has three parts:
- An in-car unit: a Raspberry Pi 5 with a Hailo HAT, an IR camera and a buzzer. It runs `pi/`, `models/` and `fusion/`.
- An Android app: `app/`, built with Expo SDK 58, React Native and TypeScript strict. `app/AGENTS.md` adds app rules; follow it.
- A cloud SOS service: `relay/`, becoming Cloud Run plus Postgres, with SMS and push.

`contracts/` holds the phone↔Pi and phone↔cloud contracts. It is changed only through a CR.

## Source of truth (read before coding, cite in every change)
- `Product Docs/`: BRD, PRD/SRS (FR-, NFR- and AC- ids), HLD, LLD, API plus `openapi/`, the ADRs, the Test Plan, the Security doc and the Deployment doc.
  - Until the `docs/product-docs` branch merges, read them at `/home/teama/projects/RTDMS-docs/Product Docs/`.
- Linear project "Sahi 1.0" (team SAH): https://linear.app/sahigp/project/sahi-10-9b42880b6117. Each task is one SAH- issue. You cannot reach Linear; the owner updates it from your report.
- Owner decisions (ADR-013 and ADR-016 to ADR-021):
  - SOS: phone SMS is the primary path; cloud SMS plus push is the second. There is **no WhatsApp**. The countdown is **30 s**. A push carries the alert only, never a name, phone number or location.
  - The watch "I'm OK" cancel is **off**.
  - Heart rate is stored on the phone by default, with a disclosure and a delete control.
  - The pilot ships as an APK; Google Play comes later.

## Hard rules
1. **One zone per branch and per PR.** Prefixes: `app/`, `pi/`, `relay/`, `contracts/`, `fusion/`, `face/`, `physio/`, `distraction/`, `docs/`, `meta/`. Never mix zones. Never commit on `main`. See `.cursor/rules/git-branching.mdc`.
2. **Use a git worktree per task:** `git worktree add ../RTDMS-<short> -b <zone>/<topic> origin/main`. Never work in another task's worktree.
3. **Do not commit or push.** The owner reviews and commits. End every task with the report below, including the exact `git add` and `git commit` command to run.
4. **Docs travel with code** (`.cursor/rules/product-docs.mdc`):
   - When behaviour changes, update the FR, AC or doc it touches in the same task.
   - A significant decision gets a new ADR (copy `ADR-000 Template.md`).
   - Never silently change a decision. Stop and ask instead.
5. **Safety and privacy invariants:**
   - Models emit scores plus quality; **fusion owns alert decisions**.
   - Bad input gives null or `UNAVAILABLE`, never a guess.
   - Never log phone numbers, names, coordinates or biometrics.
   - Never mark an SMS or SOS as "sent" or "delivered" without real evidence.
   - Nothing may silently stop SOS. If protection is lost, the user must see it.
6. **Pi performance comes first** (`.cursor/rules/pi-performance-pipeline.mdc`): every Pi change is judged with all models running at the same time.
7. **Contracts:**
   - Edit `contracts/**` only on a `contracts/` branch, as an additive change.
   - Bump the version and add a row to the history table in `CONTRACT.md`.
   - `python3 contracts/pi-link/validate.py` must pass, and notify payloads must stay at 240 B or less.
8. **Scope:**
   - Do only what the issue's acceptance criteria ask.
   - Do not refactor unrelated code or add dependencies unless the issue needs them; if it does, say so in the report.
   - In `app/`, add packages only with `npx expo install`.
9. **UI screens wait for approval.** Do not build or restyle M2 screens until the owner approves the wireframes: onboarding, Drive, SOS screen, trip recap, detection health, alert controls and brand. Logic, services and native code are fine.
10. **Never** use `--sandbox danger-full-access` or `--dangerously-bypass-approvals-and-sandbox`. If the sandbox fails, run `bwrap --unshare-net --ro-bind / / true` and fix the AppArmor profile.

## Gates (run them yourself; paste the last lines in your report)
- **app/:** `cd app && npx tsc --noEmit && npx eslint . && npx jest`. Run `npm ci` first in a fresh worktree.
- **relay/:** `cd relay && npm ci && npm run typecheck && npm run lint && npm test`
- **contracts/:** `python3 contracts/pi-link/validate.py` (needs `jsonschema`)
- **fusion/:** `cd fusion && pip install -e ".[dev]" && pytest`
- **pi/:** this machine has **no Docker**. Use a venv:
  `python3.12 -m venv /tmp/pivenv && /tmp/pivenv/bin/pip install -e fusion -e models/physiology -e "pi[dev]" && cd pi && /tmp/pivenv/bin/pytest && /tmp/pivenv/bin/ruff check . && /tmp/pivenv/bin/mypy src`
- On GitHub, CI (`.github/workflows/ci.yml`, from `meta/ci`) runs the same checks, with Docker for pi and physiology.

If a gate is already red on `origin/main` before your change, say so and show the failure. Do not "fix" unrelated failures.

## Report format (end every task with this)
1. Linear issue (SAH-n), branch and worktree path.
2. For each acceptance criterion: met or not met, and the evidence (a test name, a command output, or a device step the owner must run).
3. Files changed, grouped.
4. Docs, FR, AC and ADR ids updated.
5. Gate output (the last lines of each command).
6. Decisions you made that the issue did not specify. Make them visible; do not bury them.
7. Follow-ups and new bugs found, written as draft Linear issues: title, why, and done-when.
8. The commit command, with a message like `<zone>: <summary>` followed by `Linear: SAH-n`.
