# Sahi architecture

Expo SDK 58 (React Native 0.88, New Architecture, Hermes, React Compiler), TypeScript strict,
expo-router, Android development build. Narrative, decisions and divergences:
`Subsystems/Mobile App.md` in the vault. Endpoint shapes: [API.md](API.md).

## Folders

```
app/
├─ src/
│  ├─ app/                 routes only (expo-router)
│  │  ├─ (onboarding)/     role, consent, permissions, connect, eye-calibration, emergency-contacts, test-message, ready
│  │  ├─ (tabs)/           drive, trips, settings — each a native Stack
│  │  ├─ diagnostics       hidden screen (tap version 7x, for the Sahi team: hardware health, thresholds, switches, raw metrics)
│  │  ├─ trip/[id]         trip recap (replay, why, alert detail: trips/*)
│  │  ├─ incident/[id]     clip player (incident number, or "pi:<id>" for a unit clip)
│  │  ├─ sos, sos/*        countdown, delivery, all clear, call, recovery (outside every route guard)
│  │  └─ calibrate, contacts, pair, privacy
│  ├─ screens/             screen bodies the routes render
│  ├─ components/          design-system primitives (Text, Button, Section/Row, Banner, …)
│  ├─ theme/               tokens: colors (neutral + AlertPattern scale), type, spacing, motion
│  ├─ i18n/                en.ts (English strings and keys), t / useT helpers
│  ├─ pi/                  wire types, parsers, transport (HTTP / demo), alert presentation
│  ├─ crash/               crash detector (pure TS) + test fixtures
│  ├─ trips/               trip model, safety score ([SCORING.md](SCORING.md))
│  ├─ services/            runtime: poller, trips, alerts, monitor, emergency, permissions
│  ├─ state/               zustand stores, SQLite / secure storage
│  └─ demo/                scripted drive (shared with mock-pi), demo history
├─ modules/sahi-native/    local Expo module (Kotlin): SMS, call, notifications, motion, Wi-Fi
├─ mock-pi/                Node mock of the Pi (no dependencies, runs the TS directly)
└─ scripts/                icon renderer, screenshot script
```

## State

| Store | File | Holds | Persisted |
|---|---|---|---|
| `useSettings` | `state/settings.ts` | consent, onboarding, theme, units, base URL, demo, paused, voice/vibration, crash on/off, call target, emergency number, SOS countdown | SQLite key-value (`expo-sqlite/kv-store`), read synchronously at start |
| `useSecure` | `state/secure.ts` | emergency contacts, unit owner secret, unit hotspot SSID + password | `expo-secure-store` (Android Keystore) |
| `useLive` | `state/live.ts` | connection, last `/status`, `/alert`, `/physio`, GPS speed + fix, armed, armReason, serviceRefused, sensitivitySync | memory only |
| `useDbVersion` | `state/db-api.ts` | a counter bumped on every DB write | — |
| SQLite `sahi.db` | `state/db.ts` | trips, events, HR samples, incidents | yes; `db.web.ts` keeps the same API in memory for the web build |

## First run and pairing (`screens/setup/`)

Role → consent → permissions → keep running (`/keep-running`, also parked after setup) → pair →
calibrate → contacts → test message → ready. The step reached is kept in the key-value store
(`sahi.setup`) once consent is given, and cleared when setup finishes (`progress.ts`). An emergency
contact leaves at the first screen and is never asked for camera, SMS or unit steps.

Pairing follows `contracts/pi-link` 1.8 (`pi/pairing.ts`, `pi/pairing-code.ts`): the unit's button
opens a 60 s window, the phone takes the 16-character setup code (QR or typed), derives the hotspot
password from it, creates the owner secret, stores both in SecureStore and then claims. The running
Bluetooth link is stopped meanwhile (`holdBleLink`). Every later session and HTTP request uses the
owner secret; release builds never connect without it. The link authenticates again after 3 s of
silence, a refused write or an empty read. `forgetUnit` removes the phone’s credentials after a
fresh command result and a read of `unowned`. `clearPairing` removes them after a button reset; phones paired before 1.8 pair again once.

The test message is one real text per tap (`sahi-native` `sendTestSms`), stored as delivered, sent,
failed or unknown from Android's callbacks. Demo mode sends nothing.

## Data flow

```mermaid
flowchart LR
  subgraph PI[Pi :8080]
    S["/status"] --- A["/alert"] --- P["/physio"]
  end
  POLL[poller 5 Hz] -->|parse, null on bad input| LIVE[(useLive)]
  S --> POLL
  A --> POLL
  P -->|1 Hz| POLL
  GPS[expo-location<br/>foreground service] --> MON[monitor]
  IMU[sahi-native<br/>accel + gyro 100 Hz] --> MON
  MON -->|speed, location, armed, armReason| LIVE
  MON -->|CrashMonitor| CRASH{crash?}
  CRASH -->|yes| SOS[emergency: incident,<br/>retry queue POST /incident, countdown]
  LIVE --> UI[screens<br/>narrow selectors]
  LIVE --> ALERT[alert engine<br/>notify · voice · haptics]
  LIVE --> TRIPS[trip recorder] --> DB[(SQLite)]
  SOS -->|30 s (configurable), no "I'm OK"| SMS[SMS to contacts<br/>optional first-contact call]
```

## The polling loop (`services/poller.ts`)

- Every 200 ms: `GET /status` and `GET /alert` in parallel; every fifth tick also `GET /physio`.
  Each request times out after 1.5 s. The next tick is scheduled after the previous one finishes
  (no overlapping requests on a slow link).
- 3 failed `/status` in a row → `offline` (banner, alert output stops, trip pauses); retries every
  second; if the phone was paired by QR, re-joins the hotspot every 10 s (auto reconnect).
- A 404 on `/alert` or `/physio` marks the endpoint unsupported for 30 s (older `stream.py`).
- Re-renders: screens subscribe with selectors that return primitives or `useShallow` objects, so a
  poll that does not change a value does not re-render its component; the camera view (in setup /
  calibration) never re-renders on a poll, and live video is never rendered while driving. See
  [VALIDATION.md](VALIDATION.md) → performance.

## Alerts (`services/alerts.ts`, `alert-policy.ts`, `alerts-sync.ts`, FR-ALT-1..5)

Input: fusion's `AlertPattern` and its reasons. `alert-policy.ts` (pure) picks the category (drowsiness, distraction, phone, drinking; the unit's reason first, then the driver state), the words shared by screen, voice and notification, and the output the driver's per-category settings allow. On a rise in severity: vibration (longer per level), a spoken line, and a notification on a channel matching the sound / vibration choice. `repeated` and above repeat every 8 / 5 / 4 s (voice at most every 8 s). `max` ignores every switch and uses the `alerts_max` channel on the alarm stream. A mild `short_beep` of the same category is held for 60 s, 180 s during the first week (gentle start); stronger patterns are never held. The phone switches never mute the unit's buzzer.

Sensitivity per category goes to the unit as pi-link 1.8 `category_sensitivity`, only when health lists that capability. It shows as saved only after the unit echoes it, and is re-sent on each reconnect (30 s retry after a failure). The 1.8 unit stores it; fusion does not apply it yet.

The driver state behind the car's face on Drive comes from the models' categorical states in `/status`
(`drowsiness.state`, `hybrid.call` / `texting`). No model score is compared with a threshold anywhere in the app (`grep` for the scores: they are only displayed).

**Voice** (`services/voice-clips.ts`, ADR-023): alert lines and the SOS countdown are recorded Egyptian Arabic clips in `assets/voice/`, loaded when the alert engine starts and played with `expo-audio` over quietened music, screen off included. A clip that has not started after 0.5 s (missing native module, phone call) is dropped and `expo-speech` says the English line. Calibration prompts have no clip and stay English. The crash alarm's "Are you OK?" is separate native code.

## Drive screen and monitoring (FR-DRV-1..6, FR-SET-7)

- `services/monitor-view.ts` is the one priority order: active SOS, strongest alert, lost protection, normal. Parked Drive and the notification use it.
- Driving lock (`screens/drive/use-driving-lock.ts`): above 10, unlock below 7 km/h. With no speed the lock is held until the drive is over (no unit and no trip) for 60 s.
- `services/monitor-status.ts`, while monitoring runs: a headless JS task and a partial wake lock keep JS timers firing with the screen off; the location service's notification is rewritten in place (monitoring, unit not connected, alert); an alarm posts "Monitoring stopped" if the beat stops coming back; a refused service is flagged (`useLive.serviceRefused`) and retried when the app comes forward.
- Heartbeat: every 5 s to key-value storage. A silence over 12 s while a trip was open and the unit connected is written to the `monitoring` table with `gapUntil`; Drive then shows "Check your last drive". A pause writes a row with `gapUntil = null` (logged, not a gap).
- Detection health (`/health`, `screens/drive/health*`): one row and one fix per problem (FR-UNT-4/5).

**Demo mode** replays a two-minute drive. Tapping the "Demo drive" chip on Drive holds one state instead
(`demo/hold.ts`): each pick is sent as a new alert episode, so it always sounds. A held alarm never
starts an SOS, because that needs the unit's own `emergency` field.

## Crash detector (`crash/detector.ts`)

`detectCrash(samples, gpsSpeeds, config, extras) → CrashEvent | null`, a pure function:

1. armed: phone-only readiness evaluated via pure `armState(inputs)` (`crash/arm-state.ts`):
   enabled, monitoring not paused, fresh GPS fix (≤ 10 s), fresh IMU motion (≤ 1 s), and GPS
   speed > 20 km/h in the 10 s before impact. Independent of Pi connectivity (`live.connection`).
2. impact: |a| ≥ 4 g (gravity included), strongest local peak first;
3. confirm: GPS speed ≤ 5 km/h within 5 s, still ≤ 5 km/h 3 s later (it waits for that GPS data,
   but a late stop is decided on GPS up to 6.5 s after the impact so the countdown starts within 9 s).
   Additionally requires IMU post-impact stillness (`crash/stillness.ts`): low motion (accel
   within 1 g ± 0.25 g and gyro ≤ 0.15 rad/s) for ≥ 3 s within the 6 s following impact.
4. optional checks reported, never required: phone flipped (> 60° gravity rotation), Pi face lost
   (−1…+3 s), head jerk (not in `stream.py` yet → `null`), HR rise ≥ 25 bpm within 30 s.

`CrashMonitor` keeps ~20 s of samples and runs it every 500 ms; one event per impact (60 s
refractory). Tests: `crash/detector.test.ts` (unit, synthetic replay, real-recording replay).

## Trips data and clips (`services/trips*`, `services/clips*`)

- `trips.ts` records trips, gaps (`monitoring` table) and score deductions; `disputeAlert` and
  `setPassenger` apply the driver's feedback. An otherwise empty trip under 60 s is dropped only
  if it also has no recorded monitoring gap (FR-SET-7).
- `trips-data.ts`: retention (on trip start/end and when the Trips tab opens), `deleteTrip`,
  `deleteAllTrips`, `exportData` (trips and settings; no clips, heart rate, places or credentials).
  Nothing linked to a running SOS is removed.
- `clips.ts`: library sync and resumable download (pi-link 1.8: `Range` + `If-Range`, bearer owner
  secret). Port 8081 first, then the configured address. A clip is `<id>.part` until complete.
  A complete MP4 of the recorded size restores a downloading row after a restart (FR-CLP-3).
  Downloads and playback stop above 10 km/h.
  `clip_state` decides what is shown (`pending` is polled every 3 s while on screen; `unavailable`
  is never downloaded). The player puts 0 s ten seconds before the end of the clip.

## Settings, contacts and the contact role (`screens/settings/`, `screens/contact/`)

Settings pages are parked-only. `services/contact.ts` stores names, numbers and active flags together in
SecureStore (FR-SOS-8). Older contacts use their SQLite flag until it can be copied. An unreadable legacy
flag counts as on. SQLite keeps roles, enrolment and test results. An unreadable contact list is retried
at SOS start and shown as unavailable in Detection health, on the countdown and on the result if it
still cannot be read. Only active contacts are used for SOS. The cloud mirrors all of them
with an `active` flag.

Delete Everything (FR-SET-3) first asks native to check and clear the journal in one operation.
An SOS, outstanding SMS callbacks, scheduled sends or retries, and pending all-clears can block it.
Forget unit is a separate action in unit settings. Delete Everything removes phone data and queues
cloud registrations that cannot be reached in `sahi.cloud_delete` for the next start. The unit update
flow exists only in demo mode. A real unit shows its version.

**Invitations** (FR-CON-2): the cloud sends nothing. The code comes back to the driver's app once (`syncContacts`, or `POST /contacts/{id}/invite` for a fresh one), is held in memory only, and `services/invite.ts` texts it from the driver's SIM through the same native call as the test message, only after the driver has read the text and tapped send, never while driving or during an SOS. The state shown is Android's: delivered, sent, failed or unconfirmed. The driver's number is shared only if they turn it on (`screens/settings/share-number.tsx`).

The contact role (`services/contact-role.ts`, `relay/contact-role.ts`) takes the code (F1), then consent (F3); the code is used on the server only at consent or decline, and accepting it is the proof of the phone number, so there is no phone-check step. The sign-in token does not expire in practice; if it is refused, a new code is needed. The role uses its own cloud install, so opting out never touches the driver's one. Requests are held in memory only (no offline list after a restart), coordinates are dropped after 24 h, and an acknowledgement shows only after the service returns 201. `services/push.ts` loads `expo-notifications` lazily; without Firebase configuration no token is stored and the screens say the phone gets SMS only.

## Incident retry queue (`services/incident-queue.ts`)

Pure-core queue with injected sender and clock:
- State machine: `pending` → `sent` | `failed`.
- Exponential backoff on send failure: 2 s, 4 s, 8 s, 16 s, 32 s, capped at 60 s.
- Idempotent deduplication by `client_id` UUID v4.
- Persisted via KV storage (`sahi.incident-queue`), surviving app restarts.
- `emergency.ts` queues `POST /incident` after SOS decision; delivery failure never blocks SMS or call.

## Emergency SOS and dispatch (SAH-7, FR-SOS-1/2/4/5/7)

`emergency.ts` allocates a UUID and a local ID without querying incident history. It commits the
countdown in `SosEngine` before navigation, history and clip delivery. SQLite failures retry
independently. A continuing Pi emergency retries a failed trigger at most once every five seconds
until native confirms an active SOS covers it. The native service handles the 10 s manual or
configured 30/45/60 s crash or unresponsive countdown. The first touch on “I’m OK” can cancel as soon
as the countdown appears. Closing a cancelled or finished SOS goes through the always-available
index while guarded routes return. An optional cancellable first-contact call needs a live JS session.
It is off by default and is never replayed after process death.

`SosAndroid.kt` uses a bounded wake lock and Android short service. One serial worker owns the SOS
journal, alarm scheduling and SMS. The main looper posts work and handles foreground-service lifecycle and JS change notifications. Synchronous JS calls may wait for the worker, which never waits for main.

`LOCKED_BOOT_COMPLETED` can recover a committed SOS before first unlock. The direct-boot-aware
receiver works from a private, device-protected journal outside backup. It can use the stored fix and
dispatch due SMS without JS, SecureStore, credential-encrypted storage, or a foreground service start
from the boot broadcast. The first unlocked access migrates the prior journal by syncing a copy,
atomically renaming it in device-protected storage, then removing the old file. A pre-upgrade entry
available only in credential-encrypted storage can be recovered once the phone is unlocked.

The journal stores incident IDs and timing, names and phone numbers needed for SMS, the saved fix,
prepared SMS and all-clear text, and per-contact submission and delivery state. It erases names,
phone numbers, fixes and message text 24 h after the trigger, on the next permitted wake if delayed.
Incident timing and summary evidence remain for history reconciliation.

With no location at zero, sending waits up to 5 s (`FIX_WAIT`) for a fix, then sends with “Location
unknown”. When unlocked, the engine can seed from the enabled providers' last known fixes before
waiting for updates. Within 30 s the more accurate fix wins. Future fixes are rejected. A fix older
than two minutes is labelled stale, and the link-free GSM-7 body is at most 160 characters.
`locationOff()` reports the device Location switch.

Short wakes use `setAlarmClock` when exact alarms are allowed. An independent inexact alarm remains
armed. Detection health reports denied exact access. Doze, OEM restrictions and force-stop can delay
or prevent a wake. With a known boot count, elapsed deadlines survive wall-clock changes within a boot. A reboot or an unavailable boot count uses the original wall deadline. Beyond 30 minutes the driver must decide. Recovery arms a retry before reading
the journal, backing off from 10 s to at most two minutes after repeated storage failures. A failed
initial write retains its trigger in the live native process. SMS submission still requires a
committed row. Send now arms an earlier wake before committing approval, with the original recovery
alarms still armed until the update is durable.

Explicit private result receivers correlate UUID, recipient, attempt and part. Recovery of SUBMITTING yields UNKNOWN. All sent results must succeed, then all delivery reports must confirm receipt. Missing or unsupported PDUs give no delivery evidence. One retry follows explicit failure after 30 s or missing delivery after SENT after 60 s. A carrier may still deliver both attempts. The app mirrors evidence on change and resume. Demo uses an isolated JS timer. Non-Android composer results remain unknown. Device tests remain open.

With no radio service a text that never left is queued and retried after 30 s, then every 2 min, within the same 30 min window. The driver can retry one definitely failed contact. **All clear** (FR-SOS-6) sends an "OK" text, journalled like the SOS, only to contacts whose SOS text was sent, delivered or is unknown; a newer SOS drops a pending one.

### Cloud second path (`services/sos-cloud.ts`, `services/relay/`)

Set up only when the build has a service URL (`EXPO_PUBLIC_SOS_URL` or `expo.extra.sosUrl`); otherwise the screens say so and phone SMS works alone. The install registers once and keeps its secret in SecureStore (`relay/session.ts`, also the authenticated fetch for the contact role). One `POST /v2/emergencies` per incident (`client_id` = incident id): app alerts alone once every phone text is confirmed, SMS and app alerts as soon as one definitely failed or 60 s after dispatch. Then status and acknowledgements are polled for 30 min. An all-clear skips waiting creates and calls `/retract` for requests that may have reached the relay. The job rechecks the journal before starting a create, including after install registration. Jobs persist across restart but **run only while the app process is alive**. V2 applies one channel choice to every contact. Phone-confirmed DELIVERED contacts cannot be excluded from cloud SMS until the API supports per-contact eligibility.

## Foreground service and background sensing

- `expo-location` `startLocationUpdatesAsync` with `foregroundService` (type `location`): its
  ongoing notification ("Sahi is monitoring this trip") keeps the process alive with the screen
  off; fixes arrive in a `TaskManager` task defined at import time.
- Accelerometer + gyroscope come from `sahi-native`, not `expo-sensors`: `expo-sensors` stops its
  listeners on `onHostPause` (see `SensorProxy.kt`), which would blind the detector in the
  background. The module samples at 100 Hz on its own thread and sends one batch per 200 ms.

## Native module `sahi-native` (`modules/sahi-native`, Android only)

| Function | Android API | Why native |
|---|---|---|
| `startSos / cancelSos / sendSosNow / allClearSos / retrySos / currentSos / resumeSos` | `SmsManager.sendMultipartTextMessage` | send without a tap (needs `SEND_SMS`) |
| `locationOff()` / `openLocationSettings()` / `setShowOverLock(on)` | `LocationManager`, location settings, `setShowWhenLocked` | warn that an SOS cannot say where; keep a countdown usable on the lock screen |
| `call(number, speaker)` | `TelecomManager.placeCall` (fallback `Intent.ACTION_CALL`) | call without a tap, on speaker (needs `CALL_PHONE`) |
| `startCrashAlarm()` / `setSiren(on)` / `stopCrashAlarm()` | `AudioTrack` (`USAGE_ALARM`), `CameraManager.setTorchMode`, `setShowWhenLocked` | siren in silent mode, strobe, over the lock screen |
| `sayAlarm(text)` / `listenForOk(ms)` | `TextToSpeech` on the alarm stream, `SpeechRecognizer` (on-device when available) | the "Are you OK?" voice check |
| `canUseFullScreen()` / `openFullScreenSettings()` | `NotificationManager.canUseFullScreenIntent` (Android 14+) | the lock-screen grant |
| `keepAlive`, `updateMonitoring`, `armStopNotice` / `cancelStopNotice`, `batteryUnrestricted` | `HeadlessJsTaskContext`, wake lock, `activeNotifications`, `AlarmManager`, `PowerManager` (`Monitoring.kt`) | screen-off timers, live notification text, notice after process death |
| `notify(id, channel, title, body, url)` / `cancel(id)` | `NotificationCompat`, channels `alerts*` (one per sound / vibration choice, `alerts_max` on the alarm stream) and `sos` (alarm sound, full-screen intent) | avoids `expo-notifications`, which bundles Firebase Messaging |
| `startMotion(hz)` / `stopMotion()` + `onMotion` event | `SensorManager` on a `HandlerThread` | keeps sampling in the background |
| `joinWifi(ssid, password)` / `unbindNetwork()` | `WifiNetworkSpecifier` + `bindProcessToNetwork` | the hotspot has no internet |
| `hasTelephony()` | `PackageManager.FEATURE_TELEPHONY` | tablets |

Its manifest adds the permissions and `usesCleartextTraffic` (the Pi serves plain HTTP). On iOS /
web the module is `null` and callers fall back (open the SMS composer / dialer, which need a tap).

## Failure policy

| Situation | What the app does |
|---|---|
| Unit not connected | banner ("Unit not connected. Check it is powered on.") + reconnect loop; state shows "Unit not connected" in neutral grey; no phone alerts (the unit's buzzer does not depend on the phone); trip ends after 60 s offline; crash detection remains armed on phone (phone-only IMU + GPS, independent of unit link) |
| Unit without a proposed endpoint | that feature hides or shows a banner; nothing is guessed |
| Bad JSON / missing fields | parser returns `null` (or a `null` field); UI shows "—", never 0 |
| GPS lost (no fix 10 s) | banner "No GPS: crash detection is off"; the detector cannot arm or confirm; manual SOS still works |
| Location permission denied or Location off | as GPS lost; SOS SMS says "Location unknown"; emergency settings and the countdown say Location is off |
| SMS / phone permission denied | Android reports failure for the blocked operation |
| Notifications denied | voice + haptics still work while the app is open |
| No emergency contacts | Countdown completes and reports nobody messaged. No call |
| Emergency contacts unreadable | Sahi retries at SOS start. If the read still fails, the countdown and result say that SOS contacts are unavailable and offer the manual call path. |
| Crash while the app is in the background | `sos` notification with a full-screen intent opens the countdown |
| App killed mid-trip | the open trip is closed at its last recorded moment on next start |
| Monitoring paused | poller, trips, alerts and crash detection all stop. The Bluetooth link stays up and `pause-sync.ts` tells the unit (pi-link 1.9); until the unit confirms, the screen says it may still sound alerts |
