> **Update 2026-12-23:** section 1 is history: all eight branches are merged and pushed. Queue item 0 is done on `pi/fix-red-tests`; item 1 (SAH-7) is built on `app/sos-durable` and waits for the phone test; it also covers most of items 2 and 3, so review those before starting. The app theme is Headlights (ADR-022). Current state: `Subsystems/Open Items and Next Steps.md`.

# Handoff — Sahi 1.0 (written 2026-12-21 by Claude; owner now drives Codex directly)

Read `AGENTS.md` first. This file says **where things stand** and **what to do next, in order**.
The owner updates it as work lands. When you finish a task, include in your report the lines that should change here.

## 1. Where things stand

### Branches committed, not pushed or merged (merge in this order)
1. `docs/competitor-research`: competitor research and the review-mining report.
2. `docs/brand`: the brand foundation, logo concepts A–D and the brand skills. Logo C, "Night Road", was chosen and still needs refining.
3. `docs/product-docs` (worktree `/home/teama/projects/RTDMS-docs`): the full Product Docs set, ADR-001 to ADR-021 and the OpenAPI v2 draft.
4. `contracts/physio-ack-age` (worktree `../RTDMS-contracts`): contract v1.6 allows `physio.ack_age_s`. SAH-14.
5. `app/safety-quick-fixes` (worktree `../RTDMS-app`): watch cancel off, 30 s countdown with migration, `unresponsive` kind test, `PiHealth.contract`. SAH-9, 11, 12, 13. Its jest suite is fully green only after item 4 merges.
6. `relay/cloud-v2` (worktree `../RTDMS-relay`): cloud SOS service v2 scaffold. WhatsApp is removed; it adds Postgres, install auth, the outbox and retention. Real SMS and push are still fakes. SAH-5.
7. `meta/ci` (worktree `../RTDMS-ci`): GitHub Actions gates. SAH-4. It has never run on GitHub.
8. `meta/codex-handoff`: this file and `AGENTS.md`.

The owner pushes and opens the PRs, for example `git push -u origin docs/competitor-research && gh pr create --fill --base main`. Rebase each branch on `origin/main` after the one before it merges.

### Known red or unfinished
- **Pi:** 3 tests fail on main.
  - `test_payload_time::test_ble_http_times[False/True]` still lists `ack_age_s` as forbidden, but contract v1.6 allows it.
  - `test_user_service::test_unit_contents` expects unit args that the systemd unit no longer has.
  - Fix both on a `pi/` branch. There is no Linear issue yet; it is task 0 below.
- **App and cloud mismatch:** the app still calls the v1 relay API with a shared `relayKey`. The cloud v2 needs per-install auth. This is queue item 9, which has no Linear issue yet; the owner should create one.
- **Cloud store:** it uses JSONB aggregates where the LLD has normalized tables. Review this before production; see the comments on SAH-5.
- **Hardware the owner must handle:** the Pi reboots itself (SAH-24, likely the power supply), and the realme GT 6T device tests.

## 2. Work queue (do in order; one task = one issue = one branch = one Codex session)

**Phase M1, "Trust foundation" (due 2027-01-11). This is safety and backend work, with no new screens.**

0. **`pi/fix-red-tests`:** make the 3 Pi tests above match the current code and contract. Only fix the tests themselves if the code is right.
1. **SAH-7, C1, `app/sos-durable`: the SOS countdown must survive the app being killed.** Use your most careful model here.
   - Today `src/app/sos.tsx:45-90` runs the countdown in React state and JS timers.
   - Persist the incident UUID, the deadline and the dispatch state atomically, and run countdown plus dispatch in a lifecycle-independent Android foreground service in `app/modules/sahi-native`.
   - Recover on restart.
   - Done when: kill the process at five countdown offsets, and each time recovery keeps the deadline and the UUID, sends nothing twice, and never dispatches a cancelled incident.
2. **SAH-8, C2, `app/sos-delivery`: show delivery per contact.**
   - Today `src/services/sos-channels.ts:80-172` and `emergency.ts:140-149` count opening the SMS composer as success.
   - Track submission per recipient, use the sent and delivered callbacks, and show an explicit `unknown` state.
3. **SAH-20, `app/sos-location`:**
   - Keep one emergency ID from trigger to completion.
   - The location carries a timestamp and an accuracy.
   - A fix older than 2 minutes is labelled stale in the SMS text.
4. **SAH-10, C4, `app/crash-timing`:**
   - Reconcile `src/crash/detector.ts` (5 s stop plus 3 s GPS) with NFR-2.
   - Decide `>=4 g` or `>4 g` once, and make code, PRD, HLD and LLD agree.
   - Add a replay test.
5. **SAH-23, `app/android-background`:**
   - Declare foreground-service types and handle Doze, exact-alarm denial and Android 15 boot limits.
   - Show a "protection lost" banner when blocked. That banner is logic plus a minimal banner; it is not an M2 screen.
6. **SAH-17, `pi/secure-pairing`:**
   - Open the pairing window with a physical button; pair by QR or typed code.
   - One owner, with revoke; a token is enforced on every write.
   - No `--ble-open` in production.
7. **SAH-19, `pi/http-auth`:** require a bearer token from pairing on every HTTP route, including `/stream.mjpg`.
8. **SAH-18, `app/secure-pairing`:** the app side of pairing: guided pairing, reconnect, forget and re-pair, and refusing a second phone. Use plain existing UI for now; the restyle waits for wireframes.
9. **(new issue — owner creates it) `app/relay-v2-client`:** move the app to the cloud v2 API. Register the install, store the secret in SecureStore, and send `client_id`. Remove `relayKey`.
10. **SAH-15, `contracts/ports`:** settle on one port table and align the contract, the Pi config, systemd and the app defaults.
11. **SAH-16** (docs): update `app/docs/API.md` to describe 1 Hz notify.
12. **SAH-21:** a secure random install ID (`expo-crypto`), and `PRAGMA foreign_keys` set before schema creation.
13. **SAH-22:** the heart-rate disclosure and delete control. The logic and the Settings toggle are fine to build; the onboarding copy waits for wireframes.
14. **SAH-25, `fusion/thresholds`:** apply the stored fusion thresholds in `decide()`.

**Phase M3 backend can run in parallel, because it touches no UI:** SAH-39 (cloud API hardening), SAH-40 (SMS provider), SAH-41 (FCM push), SAH-43 (abuse controls) and SAH-44 (Cloud Run deploy). Do them in `relay/` branches.

**Blocked on owner approval of the wireframes:** SAH-26 to SAH-34 (logo, icon, tokens, Skia dial, components, Drive, onboarding, detection health, alert controls), plus SAH-45, SAH-48, SAH-49 and SAH-50 (UI parts).

**Needs the owner or hardware:** SAH-24 (reboots), SAH-36 (2 h screen-off drive), SAH-38 (Hailo benchmark), SAH-46 (two-phone SOS test) and SAH-55 (pilot).

## 3. How to run one task (the loop)
1. The owner picks the next item and pastes the kickoff prompt from `.codex/QUOTA-GUIDE.md`, naming the SAH id.
2. Codex reads `AGENTS.md`, this file, the issue text (pasted by the owner) and the cited FR, AC and ADR ids in Product Docs.
3. Codex creates the worktree and branch, implements, and updates the docs.
4. Codex runs the gates and reports in the `AGENTS.md` format.
5. The owner reads the diff (`git -C ../RTDMS-<x> diff`), re-runs the gates if in doubt, then commits, pushes, opens a PR and moves the Linear issue.
6. If changes are needed, resume the same session with only the delta. Do not start over.
