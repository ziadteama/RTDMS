---
title: "Eye Calibration (Phone-to-Pi EAR Ratio)"
tags:
  - subsystem
  - calibration
  - vision
  - face
  - pi
aliases:
  - Eye Calibration
  - phone eye calibration
status: deployed-camera-service-unverified-ble
updated: 2026-11-22
---

# Eye Calibration (Phone-to-Pi EAR Ratio)

↑ [[Home]] | Runtime: [[Pi Runtime]] | Models: [[Face Subsystem]], [[Distraction Subsystem]] | Contract: `contracts/pi-link/CONTRACT.md`

Cross-camera eye calibration transferring phone-measured eyelid closure characteristics to the [[Pi Runtime]] and [[Face Subsystem]] without transferring raw EAR values.

## Pi side

### Why and transfer math

Raw phone Eye Aspect Ratio (EAR) does not transfer to the Pi camera due to different mounting angles, lenses, and distances. The Pi uses only the ratio measured on the phone:

$$\text{closed\_ratio} = \frac{\text{ear\_closed}}{\text{ear\_open}}$$

- **Math**: $\text{ear\_closed}(\text{Pi}) = \text{closed\_ratio} \times \text{ear\_open}(\text{Pi})$. The baseline $\text{ear\_open}(\text{Pi})$ is the Pi's own (calibrated or default `0.30`, then adapted). Example: ratio `0.38`, Pi open `0.30` $\to$ closed `0.114`.
- **Adaptation**: `BaselineAdapter` recomputes $\text{ear\_closed} = \text{closed\_ratio} \times \text{adapted\_ear\_open}$ after every adaptation step. The existing floor ($\text{closed} + 0.05$) is unchanged; profiles without `closed_ratio` behave as before.
- **Scope**: Gaze and head-pose values stay from the Pi's own profile.

### Validation

Validated via `profile_from_phone` (`models/face/src/dms_face/calibration.py`) against `contracts/pi-link/schemas/phone_calibration.schema.json`:
- `source`: `"phone"`
- `closed_ratio`: finite float in `0.1..0.8`
- `quality`: `"good"` or `"fair"` (`"poor"` rejected)
- Eyelid delta: $\text{ear\_open} - \text{ear\_closed} \ge 0.04$
- Field types and no unknown keys.

Rejections return HTTP 400 `{"ok":false,"error":reason}` or a failed BLE `command_result` with the reason. The old profile is retained and status shows `"calibration failed: <reason>"`.

### Integration paths

- **HTTP**: `POST /calibrate` with a JSON body (`models/distraction/scripts/stream.py`). An empty body runs the legacy Pi-camera routine.
- **BLE**: command `{"cmd":"calibrate","profile":{...}}` in `pi/`. Calibrate without `profile` now starts the camera run (the unused `calibrate_requested` flag was removed).
- **Pipeline hand-off**: lock-guarded and applied outside the lock. The profile is persisted to `profiles/<name>.json` with `closed_ratio`.
- **Status output**: `"calibrated (phone)"`, `calibrated: true`, `calibration: "ok"`.

### Tests and deployment

- **Tests**: `models/face` 93 passed (new `test_phone_calibration.py`), `models/distraction` 125 passed + 21 phone tests when `models/face` is on the path, `pi/` 167 passed with `ruff` and `mypy --strict` clean. PR: #49 (`pi/phone-calibration`).
- **Deploy result (2026-11-22, Pi 100.113.107.122)**: User-approved live deployment (backup `~/rtdms/.bak-20261122-024539`). 3 files copied, `systemctl --user restart rtdms-camera`. Verified `/status` 200, POST fixture $\to$ 200 + `"calibrated (phone)"` + saved `ear_closed` 0.114 (`0.38 x 0.30`), POST quality poor $\to$ 400 `"poor eye signal"`, empty POST starts camera run. Test profile deleted and service restarted (no profile existed prior); no rollback needed; `throttled=0x0`. Note: the `pi/` runtime itself is not running on the Pi.

### Limitations and unvalidated assumptions

- **Camera geometry**: IR camera, mounting angle, and 180 degree rotation make EAR scale differ. The assumption that closed/open scales alike across cameras is NOT yet validated on real drivers (requires calibrating drivers both ways and comparing phone-derived closed EAR against the Pi's own two-phase closed value).
- **Open baseline propagation**: Ratio is applied to the Pi's adapted open value, so a bad Pi open baseline propagates.
- **Feature limits**: No gaze or head-pose from phone.
- **Hardware gaps**: BLE path is untested on hardware. The Pi's own two-phase run remains the fallback.

## App side

Code: `app/src/calibration/`, `app/modules/sahi-native/` (`SahiFaceView`), `app/src/services/calibration-sync.ts`, `app/src/screens/calibration/`. App note: [[Mobile App]]. UX: `app/docs/ux/flow-9-eye-calibration.md`.

### What it measures

The phone's front camera measures the driver's own Eye Aspect Ratio twice, eyes open and eyes closed. Only the ratio `closed_ratio = ear_closed / ear_open` matters to the Pi (see [[#Why and transfer math]]); the raw values travel in the payload for checks but are not applied.

- **`SahiFaceView`**: native Expo view (CameraX front camera + MediaPipe Face Landmarker, `face_landmarker.task` bundled in the app). `onFace` events at 15 Hz or less carry EAR, yaw, pitch, face box and luma. EAR is an exact port of `models/face/src/dms_face/metrics.py`. EAR is marked invalid when `|yaw| > 30` or `|pitch| > 25`.
- **Profile maths**: pure TypeScript port of `build_profile` (`app/src/calibration/build-profile.ts`). The first 2 s of the eyes-open phase are discarded (settle; none in the closed phase), then median + MAD. Rejected unless open minus closed EAR is at least 0.04. Quality from SNR = separation / noise: 40 or more `good`, 20 or more `fair`, else `poor`. Failure reasons: `too_dark` (luma below 40), `no_face`, `head_turned`, `eyes_not_shut`, `too_few_samples`.
- **Payload**: `contracts/pi-link/schemas/phone_calibration.schema.json`, stored in app settings as `eyeCalibration` (with `syncedAt`).

### Flow

Intro (about 20 s, park first), framing (oval + three ticks: face in oval, good lighting, looking straight ahead; continues after the face holds still), eyes open 10 s, eyes closed 3 s (spoken cue and haptic at each phase start, spoken "Open." and success haptic at the end), result (grade, Save / Retry, sync line; a poor grade offers Retry and Save anyway), plus one failure screen per reason above. Entry points: onboarding (step after connect, skippable with Later), Settings > Unit "Eye calibration" (shows the last grade or "not done"), Settings > Unit "Driving position" (the existing Pi-camera calibration, unchanged), and the Drive state detail line, which links here when no eye calibration is saved or the Pi reports itself uncalibrated. Screens: `app/docs/ux/flow-9-eye-calibration.md`.

### Data and privacy

- No frame is stored or sent; only the numeric payload leaves the phone.
- The camera runs only while the view is mounted (unbound on detach).
- `FakeFaceSource` replaces the camera on web, in Jest and in demo mode.

### Sync to the Pi

`calibration-sync.ts` sends `POST /calibrate` over HTTP now; a BLE `calibrate` command is a documented hook, not wired. It sends when `eyeCalibration` exists with `syncedAt` null and the unit is online, retries on reconnect, and sets `syncedAt` on 200. A 400 is not retried for the same calibration. Demo mode sends nothing and never marks synced.

### Status and limits

- **Tested**: Jest (maths, sync, settings, `FakeFaceSource`, face metrics); sync against the mock Pi only.
- **Not verified on the device**: camera and face view on the real phone, voice and haptic cues, real sync to the Pi.
- **Build**: all of the above is in the PR app/phone-calibration (guided screens, entry points, native view, maths, sync); dev build 00006dd7-29c3-48d8-8110-ea1f2838c5bf on EAS.
- Pi-side limits (cross-camera assumption unvalidated, BLE untested) are listed under [[#Limitations and unvalidated assumptions]].

## Fresh start after calibration (contract v1.6)

Branch `pi/perclos-reset-after-calibration` (2026-11-23). Contract: `contracts/pi-link/CONTRACT.md` → "Drowsiness reset (v1.6)".

### Problem

The Pi-camera run ends with 3 s of eyes shut on purpose. The unit already rebuilt its drowsiness pipeline the moment the run ended, but the driver's eyes were usually still shut then. Those seconds landed in the brand-new PERCLOS windows (20 s fast, 60 s primary): 2–3 s closed out of the first 10 s reads as 20–30 %, above the drowsy threshold (25 %). PERCLOS only drops as open-eye time fills the window, so the unit kept reporting **drowsy** for up to a minute after a good calibration.

### Automatic fresh start (Pi-camera run)

`models/distraction/scripts/drowsiness.py` (`Drowsiness.feed`):

1. When the run ends (success **or** failure), the unit reports nothing: `drowsiness.state` is `"starting"`, so fusion has nothing to alert on.
2. It waits until the eyes are seen open (`EyeState.OPEN`), at most `REOPEN_GRACE_S` = 5 s.
3. Then `Drowsiness.reset()` rebuilds the face pipeline: PERCLOS windows, blink and eye-closure history start empty; the new (or, after a failure, the old) driver profile is kept.
4. PERCLOS then warms up for about 10 s (`min_window_s`) before it reports again; a long eye closure can still alert meanwhile.

The phone-calibration path (`POST /calibrate` with a `phone_calibration` body) is unchanged: it already rebuilds the pipeline when the profile arrives, after the eyes are open again.

### Manual reset

For any other time eyes-shut seconds should not count (a test, a demo, a false start):

| Path | How |
|---|---|
| App | Live tab → **Reset drowsiness** (hidden in the driving view, so it cannot clear a real alert while driving) |
| BLE | `command` `{"cmd":"reset"}` → `{"ok":true}` |
| HTTP | `POST /reset`, empty body → `{"ok":true}` (also a button on the `stream.py` camera page) |

Effect: same as step 3 above. Profile and calibration stay; only the history is emptied. The request is queued (`Shared.reset`) and applied on the pipeline thread on the next frame.

### Code

- Pi vision: `models/distraction/scripts/drowsiness.py` (`reset()`, `reopen_deadline`, `REOPEN_GRACE_S`), `models/distraction/scripts/stream.py` (`Shared.reset`, `POST /reset`, page button).
- Pi runtime: `pi/src/rtdms_pi/sources.py` (`FrameSource.reset_drowsiness`), `pi/src/rtdms_pi/ble/handlers_command.py` (`cmd == "reset"`), `ble/phone_service.py`, `ble/server.py`.
- Contract: `contracts/pi-link/schemas/command.schema.json` (`reset` in the `cmd` enum), `CONTRACT.md` v1.6. Additive: `CONTRACT_VERSION` stays `1`, so old apps and units keep working (an old unit drops `reset` as not in its command enum; the app's request times out and the button just does not confirm).
- App: `app/src/screens/live/index.tsx` (`ResetDrowsiness`), `app/src/pi/ble/codec.ts`, `app/src/pi/ble/transport.ts` (`/reset` → BLE command), `app/src/pi/transport.ts` (demo), `app/mock-pi/server.ts`, `app/src/i18n/en.ts` (`live.reset`, `live.resetDone`).

### Tests and status

- `models/distraction/tests/test_fresh_after_calibration.py` (4 tests: quiet until eyes open then fresh, grace ends after 5 s, failed run also starts fresh, manual reset). With the existing calibration tests: 26 passed, `ruff` clean.
- `pi/tests/test_ble_service.py`: `reset` without a source → bounded failure, with a source → `{"ok":true}`. Touched `pi/` suites: 85 passed. `contracts/pi-link/validate.py`: all fixtures ok.
- App: `transport.test.ts` gained a `reset` case. **Not run**: Jest and `tsc` (no Node.js on the machine that made the change).
- **Not verified on hardware**: the reopen detection and the reset on the real Pi, and the button on a phone.
- Contract change still needs the coordinator's ACK (see the contract's change process).
