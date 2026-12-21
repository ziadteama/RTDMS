# Using Codex on Sahi without burning your quota

These notes are for the owner. The models listed are the ones in this machine's `~/.codex/models_cache.json`
(Codex CLI 0.178) as of 2026-12-21. Your config's default is `gpt-6.2-sol` at `medium` effort, which is a good default.

## 1. What drives the cost
Each run costs roughly **model size × reasoning effort × how much it reads and writes**.
- A bigger model and higher effort make every turn more expensive.
- A long session gets more expensive per message, because the whole history is resent every turn.
- Letting it "explore the repo" is the hidden cost: it reads dozens of files you could have named.

## 2. Pick the model by the task
| Task | Model | Effort |
|---|---|---|
| Typos, docs edits, renaming, a one-line test fix, a README | `gpt-6-luna` or `gpt-reserve` | low |
| Most issues: a feature in one zone, bug fixes, tests (e.g. SAH-16, 21, 25, 15, the Pi red tests) | `gpt-6.2-sol` (your default) | medium |
| Safety-critical or tricky design: durable SOS (SAH-7), delivery truth (SAH-8), secure pairing (SAH-17/19), the Android background rules (SAH-23), cloud auth and abuse (SAH-39/43) | `gpt-6.3-astra` | medium; use high only if medium fails |
| A second opinion or review of a diff, with no edits | `gpt-6.2-sol` via `codex review`, or astra read-only for safety code | medium |

Avoid `xhigh`, `max`, `ultra` and `persistent` unless one specific hard bug defeated `high`. They cost many times more.
`--subagents` multiplies usage, so leave it off.

## 3. Set up profiles once (copy into `~/.codex/config.toml`)
```toml
[profiles.cheap]
model = "gpt-6-luna"
model_reasoning_effort = "low"

[profiles.dev]
model = "gpt-6.2-sol"
model_reasoning_effort = "medium"

[profiles.safety]
model = "gpt-6.3-astra"
model_reasoning_effort = "medium"
```
Profiles live in `~/.codex/cheap.config.toml`, `dev.config.toml` and `safety.config.toml` (already set up). Easiest start: `sahi-task SAH-<n>` (picks the profile from `.codex/issues/`), then `sahi-land "<summary>"` from the worktree.

## 4. Habits that save the most
1. **Run one task per session.** Start a fresh `codex` for each SAH issue, so old context is not resent.
2. **Resume, don't restart, for fixes on the same task.** Use `codex resume --last` (interactive) or `codex exec resume --last "<only what to change>"`. Re-explaining from scratch costs more than resuming.
3. **Name the files.** A brief that says "edit `app/src/app/sos.tsx:45-90` and `app/modules/sahi-native/...`" saves the model from searching. The handoff already cites file and line for most items.
4. **Paste the issue text** from Linear instead of letting it guess. The acceptance criteria tell it when to stop.
5. **Tell it to stop and ask** instead of exploring alternatives. AGENTS.md already says so.
6. **Run the gates yourself** when a run looks done. That is cheaper than asking Codex to "double-check everything".
7. **Don't paste huge logs.** Paste the failing test name and the 20 lines around the error.
8. **Do UI only after the wireframes are approved.** Redoing screens is the most expensive kind of rework.
9. **Check your remaining limits** inside interactive `codex` with `/status`. When you get close to the limit, drop to `gpt-6.2-sol` low or `gpt-reserve` for the easy items in the queue.

## 5. The kickoff prompt (paste into `codex -p <profile>`, started inside `/home/teama/projects/RTDMS`)
```
Task: Linear SAH-<n> — <title>.
Read AGENTS.md and .codex/HANDOFF.md first and follow them exactly (worktree + zone branch, no commit, gates, report format).
Issue text:
<paste the issue's Why / What / Done when / Refs / Branch from Linear>
Product Docs are at /home/teama/projects/RTDMS-docs/Product Docs/ until docs/product-docs merges.
Read only the files the issue and its refs name unless you are blocked; if blocked or a decision is needed, stop and ask me.
```
For a fix on the same task, resume the session and send only:
`Change: <what>. Keep everything else. Re-run the gates and give the report again.`

## 6. Commit after each task (you own this)
```
cd ../RTDMS-<worktree>
git diff --stat && git diff            # read it
<re-run the gate line from AGENTS.md>
git add <zone dir> && git commit -m "<zone>: <summary>

Linear: SAH-<n>"
git push -u origin <branch> && gh pr create --fill --base main
```
Then move the Linear issue to In Review and paste Codex's evidence list as a comment.
