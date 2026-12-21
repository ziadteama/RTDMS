---
name: sahi-task
description: Work one Sahi/RTDMS Linear issue (SAH-n) end to end, inside its worktree, by the repo's rules and on a tight quota. Use when the prompt names a SAH- issue, says "next task", or mentions the Sahi 1.0 queue or handoff.
---

# sahi-task: one Linear issue, done right and cheaply

The owner launched you with `sahi-task SAH-<n>`. That script already:
- made the worktree and the zone branch;
- put you in that worktree;
- picked your model and effort.

**You cannot commit or create branches.** The sandbox keeps `.git` read-only by design. The owner lands your work with `sahi-land`.

## Steps
1. **Load the context, and only that:**
   - `AGENTS.md`: the rules. Follow them exactly.
   - `.codex/HANDOFF.md`, only sections 1 and 2: the current state, and where this issue sits in the queue.
   - `.codex/issues/SAH-<n>.md`: why, what, done-when, refs, branch.
   - The files and line ranges named in **Refs**, plus the FR, AC and ADR ids it cites, from `Product Docs/`. Until `docs/product-docs` merges, Product Docs live at `/home/teama/projects/RTDMS-docs/Product Docs/`.
   - Do not survey the repo. Open other files only when a named file points to them.
2. **Check the fit:**
   - Is `git branch --show-current` the issue's branch? Is the issue blocked, as UI waiting for wireframe approval, or as owner/hardware work, per HANDOFF section 2?
   - If it is blocked, wrong or unclear, **stop and ask in 3 lines or fewer**.
3. **Baseline:**
   - Run only this zone's gate from `AGENTS.md`, once, before editing. In a fresh worktree run `npm ci` first.
   - Note any failure that already exists, so you never get blamed for it or "fix" it.
4. **Implement** the smallest change that meets every "Done when" item:
   - Tests come first for safety logic.
   - Update the docs, FR and AC this touches in the same change.
   - A significant decision gets a new ADR; anything that changes an owner decision means stop and ask.
5. **Gates:**
   - While iterating, run only the relevant test files.
   - Run the zone's full gate once, at the end.
6. **Report** in the `AGENTS.md` format, which ends with the commit summary line. Also add:
   - the lines of `.codex/HANDOFF.md` that should change, such as the issue moving to "landed" or new known-red items;
   - any new follow-ups, as draft Linear issues.

## Quota rules (follow these; the owner pays for every token)
- **Read narrowly.** Use `rg -n` and `sed -n 'a,bp'` on named files, not whole-file dumps of large files. Never `cat` lockfiles, snapshots, build output or `node_modules`.
- **Keep command output short.** Pipe it through `tail -n 40`. For jest use `--silent`, and filter with `| grep -E "Tests:|FAIL|●"`. For pytest use `-q`.
- **Plan briefly, then act.** Do not explore alternatives; when you hit a real fork, ask.
- **Do not re-run green gates** "to double-check". Re-run only after a change.
- **Use no subagents** and no web browsing, unless the issue needs current external docs. Expo API questions are the exception: follow `app/AGENTS.md` and fetch the versioned Expo docs page, not search results.
- **If the task is clearly a mismatch for your model,** say so in one line at the start, so the owner can relaunch: trivial work running on `safety`, or hard safety logic running on `cheap`.
  - `cheap` (gpt-6-luna, low): docs, renames, one-line fixes.
  - `dev` (gpt-6.2-sol, medium): most issues.
  - `safety` (gpt-6.3-astra, medium): durable SOS, delivery truth, crash timing, pairing and auth, Android background limits, cloud auth and abuse.
  - Never suggest xhigh, max, ultra or persistent.

## Fixes after review
The owner resumes this session (`codex resume --last`) and sends only the change. Apply it, re-run the zone gate, and send the report again. Do not redo the whole task.
