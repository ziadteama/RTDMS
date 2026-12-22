---
title: "07 LLD - Data Model"
tags: [product-docs, architecture, lld, data-model]
status: draft
owner: unassigned
created: 2026-12-21
sources: [app/src/state/db.ts, app/src/state/storage.ts, app/src/state/secure.ts, app/src/state/settings.ts, app/src/state/emergency-settings.ts, app/src/state/incident-queue.ts, app/src/trips/score.ts, app/src/trips/model.ts, app/src/crash/detector.ts, app/src/services/unresponsive.ts, app/src/services/alert-policy.ts, pi/src/rtdms_pi/incidents/store.py, pi/src/rtdms_pi/incidents/ring.py, pi/src/rtdms_pi/pairing.py, pi/src/rtdms_pi/settings.py, pi/src/rtdms_pi/ble/auth.py, fusion/src/dms_fusion/emergency.py, fusion/src/dms_fusion/policy.py, relay/src, contracts/sos-relay/CONTRACT.md]
---

**Purpose:** Low-level design — what is stored where, the key algorithms, state machines and auth boundaries.
**Audience:** engineers implementing or reviewing app, Pi or cloud code.
**How to keep it current:** the phone and unit sections are read from code (2026-12-21); re-read the cited file when it changes. The cloud section is a *proposal* and must be reconciled with the OpenAPI draft ([[openapi/sos-service-v2.yaml]]).

See also [[06 HLD - Architecture]], [[08 API and Integration Specs]].

## 1. On-phone data

### 1.1 SQLite `sahi.db` (`app/src/state/db.ts`; WAL; web build keeps the same API in memory)

| Table | Columns | Notes |
|---|---|---|
| `trips` | `id` PK autoinc, `started_at` INT ms NOT NULL, `ended_at` INT NULL, `demo` INT 0/1, `score` REAL NULL, `summary` TEXT (JSON `TripSummary`) | open trip = `ended_at IS NULL`; closed at last recorded moment on next start |
| `events` | `id` PK, `trip_id` FK→trips CASCADE, `t` INT ms, `kind` TEXT, `value` TEXT, `detail` TEXT NULL; index `(trip_id,t)` | alert onsets, crash/sos/unresponsive |
| `hr` | `trip_id` FK, `t`, `bpm` REAL; index `(trip_id,t)` | when setting `saveTripHeartRate` is on — **on by default** (ADR-021); disclosure and a delete control required |
| `incidents` | `id` PK, `trip_id` INT NULL, `t` INT, `data` TEXT (JSON) | JSON holds: `kind` crash/manual/unresponsive, `gPeak`, `lat`, `lon`, `piId`, `outcome` pending/cancelled/sent/failed, `checks`, `motion [[t,g]]` ~20 Hz, `clipPath`, `smsSent`, `called` |

`PRAGMA foreign_keys = ON` is executed *after* table creation (assumption — confirm that cascade holds; `deleteTrip` deletes children explicitly anyway). `deleteDemo()` and `wipe()` exist. Note: `incidents` has no per-contact delivery rows today (channel states live in memory in `sos-channels.ts`) — a gap for the planned delivery history.

### 1.2 KV store (`expo-sqlite/kv-store`, `storage.ts`, synchronous; in-memory fallback)

| Key | Content |
|---|---|
| `sahi.settings` (zustand persist, version 1) | `Settings` below |
| `sahi.incident-queue` | `{entries[], sent[]}` retry queue for the unit's `incident` write (states pending→sent/failed, backoff 2→60 s, dedupe by `client_id`) |

`Settings`: `consentedAt`, `onboarded`, `theme` (dark/light/system), `units` (kmh/mph), `baseUrl` (default `http://10.42.0.1:8080`), `demo`, `paused`, `saveTripHeartRate`, `sound`, `volume`, `vibration` (off/light/strong), `crashDetection`, `callTarget`, `emergencyNumber` (3–15 digits, default 123), `sosCountdownSeconds` (30/45/60, **default 45 today; decided default is 30 s** — issue "Set the SOS countdown to 30 seconds"; manual SOS is 10 s), `relayUrl?`, `relayKey?` (legacy WhatsApp relay, to be removed), `driverName` (default "Driver"), `eyeCalibration` (`closedRatio, earOpen, earClosed, snr, quality, at, syncedAt`), `bleName`, `bleDeviceId`.

### 1.3 Secure store (Android Keystore via `expo-secure-store`, `secure.ts`)

| Key | Content |
|---|---|
| `sahi.contacts` | JSON `Contact[]` `{id,name,phone,relayStatus?}` |
| `sahi.wifi` | JSON `{ssid,password}` of the unit's AP |
| `sahi.cloud_install`, `sahi.contact_install` | per-install id, secret and service URL: driver role and contact role separately |
| `sahi.contact_identity` | verified contact phone, session token, expiry, consent |
| `sahi.cloud_delete` | cloud installs still to delete after "delete all data"; survives the wipe |
| `sahi.pi_token` | BLE/HTTP pairing token `K` |

`wipe()` clears them, except `sahi.cloud_delete`. Web build uses `localStorage` (dev only).

### 1.4 Memory only
`useLive` (connection, last status/alert/physio, GPS, armed, `armReason`), sample buffers (~20 s IMU/GPS).

## 2. On-unit data (`pi/src/rtdms_pi/`, state dir default `/var/lib/rtdms`, user service `~/.local/state/rtdms`)

| Item | Where | Content / rules |
|---|---|---|
| `token` | `<state>/token`, mode 0600 | `secrets.token_urlsafe(18)`, ≥16 chars; created on first start; `rotate_token()` unpairs everyone; never logged |
| Wi-Fi PSK | `load_or_create_psk` (0600) | 24 random alphanumerics |
| `settings.json` | `<state>/settings.json` | `profile`, `profiles`, `sensitivity`, `eye_closure_s` 2.0, `offroad_gaze_s` 2.0, `phone_s` 1.0, `detectors{drowsiness,distraction,phone,physiology}`; merged on write, callers validate |
| Frame ring | memory (`FrameRing`) | 25 s @ ≤10 fps, ≤64 MB; entries `{t_mono,t_wall,jpeg|None,status,alert}`; **jpeg is None today** (build plan: fix `main.py`) |
| Incidents | `<state>/incidents/<id>/` | id = `YYYY-MM-DDTHH-MM-SS-mmmZ`; files `meta.json`, `data.jsonl`, `clip.avi` → `clip.mp4`; only allow-listed status keys (`fps, face, state, perclos, openness, blink_rate, closure_ms, calibrated, calibration, camera_covered, call, texting, phone_p`) and alert keys (`pattern, reasons, t`) are persisted — **no raw physiology / HR / IBI** (Report 4.3.1.1) |
| Retention | `IncidentStore` | max **20** incidents (oldest by `t_crash` evicted), ≥**500 MB** free-disk floor; `client_id` index rebuilt from `meta.json` (idempotency) |
| Driver profile | face subsystem | `closed_ratio` from phone calibration; gaze/head-pose from driving-position run |

Unit stores no video except incident clips; nothing leaves the unit unless the paired phone fetches it.

## 3. Planned cloud schema (Postgres) *(planned — proposal)*

Principles: store only what SOS needs; no trips, biometrics, footage; coordinates deleted after 24 h; delivery and acknowledgement are separate states; every send idempotent.

```mermaid
erDiagram
  installations ||--o{ identities : "may verify"
  installations ||--o{ device_tokens : has
  installations ||--o{ contact_relationships : "as driver"
  identities ||--o{ contact_relationships : "as contact"
  installations ||--o{ emergencies : raises
  emergencies ||--o{ delivery_attempts : fans_out
  emergencies ||--o{ acknowledgements : receives
  contact_relationships ||--o{ delivery_attempts : target
  contact_relationships ||--o{ acknowledgements : by
  identities ||--o{ device_tokens : "contact devices"
  installations {
    uuid id PK
    text auth_key_hash
    text driver_name
    timestamptz created_at
    timestamptz last_seen_at
    timestamptz deleted_at
  }
  identities {
    uuid id PK
    text phone_e164 UK
    timestamptz verified_at
    text locale
  }
  contact_relationships {
    uuid id PK
    uuid driver_installation_id FK
    text contact_name
    text contact_phone_e164
    uuid contact_identity_id FK
    text status "invited|accepted|declined|opted_out"
    text invite_code_hash
    timestamptz invite_expires_at
    timestamptz created_at
  }
  device_tokens {
    uuid id PK
    uuid installation_id FK
    uuid identity_id FK
    text fcm_token UK
    text platform
    timestamptz updated_at
  }
  emergencies {
    uuid client_id PK
    uuid installation_id FK
    text kind "crash|manual|unresponsive"
    text status "active|retracted|resolved"
    bigint t_event_ms
    numeric lat "nullable, purge 24h"
    numeric lon "nullable, purge 24h"
    float accuracy_m
    timestamptz created_at
    timestamptz coords_purge_at
  }
  delivery_attempts {
    uuid id PK
    uuid emergency_id FK
    uuid relationship_id FK
    text channel "sms|push"
    text status "queued|sent|delivered|failed|undeliverable"
    text provider_ref
    int attempt
    text error_code
    timestamptz updated_at
  }
  acknowledgements {
    uuid id PK
    uuid emergency_id FK
    uuid relationship_id FK
    text kind "seen|on_my_way|called_driver"
    timestamptz at
  }
```

Table notes:
- `installations`: anonymous, created by `POST /v2/installs`; `auth_key_hash` = hash of a per-install secret (replaces the APK-embedded bearer key). `DELETE` → soft-delete + cascade purge.
- `contact_relationships`: ≤5 per installation (carried from v1). Phone numbers are personal data — mask in logs (last 4). A contact without the app is SMS-only (`contact_identity_id` NULL); accepting the invite + OTP links an identity and enables push.
- `delivery_attempts`: SMS rows get statuses from provider callbacks; push rows from FCM send results. "Delivered" only with explicit provider evidence; push `sent` ≠ seen.
- `acknowledgements`: a human acting (distinct from delivery).
- Retention: coordinates have a **hard maximum of 24 h** from creation, including queued jobs, logs and backups (assumption — confirm). The on-write purge and a frequent sweep (not only a nightly job) null `lat/lon` at `coords_purge_at` (created_at + 24 h); queued send payloads carry no coordinates beyond that point; logs mask them. The coordinate-free emergency row is kept for 30 days to show delivery history (assumption — confirm); rate-limit counters in cache.
- Rate limits carried from v1 (assumption — confirm): 5 contacts/install, 5 SOS/install/hour, 60 req/min/key.

## 4. Key algorithms

### 4.1 Alert episode logic
- **Unit** (`fusion/src/dms_fusion/policy.py` `AlertPolicy`, wired in `pi/src/rtdms_pi/safety.py` `Safety.finish`): per-frame decisions → one alert at a time by priority rank; hold an alert `hold_s = 3 s` after its cause clears; per-pattern cooldown before the same alert restarts (MAX never held back); silent while calibrating. Output carries `episode` (contract v1.5).
- **Phone** (`app/src/services/alert-policy.ts` `decideAlert`): starts presentation (voice/haptics/notification) only when the `episode` id changes or the pattern escalates (`isEscalation`); identical payloads never restart cadence; repeat voice 8 s for repeating patterns. No model score is compared with a threshold in the app.

### 4.2 Crash detector (`app/src/crash/detector.ts`, `arm-state.ts`, `stillness.ts`)
Arm: enabled, not paused, GPS fix ≤10 s, IMU ≤1 s, GPS >20 km/h in the 10 s before impact. Impact: |a| ≥4 g (code accepts exactly 4 g, `detector.ts:137`). Confirm: GPS ≤5 km/h within 5 s and still ≤5 km/h 3 s later, plus IMU stillness (|a|≈1 g ±0.25 g, gyro ≤0.15 rad/s) ≥3 s within 6 s. Optional checks (never required): flipped >60°, Pi face lost, head jerk, HR rise ≥25 bpm/30 s. 60 s refractory; evaluated every 500 ms. Worst case from impact to confirmation is over 8 s (up to 5 s to stop + 3 s still check + polling), which drives NFR-2's 9 s countdown threshold (astra C4). No hardware/real-drive validation implied — see replay tests only.

### 4.3 Unresponsive timer (`fusion/src/dms_fusion/emergency.py`)
`EmergencyMonitor`: NORMAL → WAITING when continuous eye closure ≥ **8 s** (alarm MAX) → EMERGENCY if no response within **10 s** (watch worn) / **20 s** (camera only) / **5 s** (HR <40 or >150 at good quality). Response clears: watch ACK (`ack_age_s ≤ 2.0`, `safety.py`) or eyes open ≥1.5 s; wrist motion and face loss are not responses. Reset while calibrating. Output → `alert.emergency="unresponsive"`; the app (`unresponsive.ts`) fires one SOS per episode unless one is pending.

### 4.4 Trip score (`app/src/trips/score.ts`)
`rate = (Σ weight×onsets + phone_s/10) / max(hours, 1/6)`, `score = round(100·exp(−rate/40))`; weights short_beep 1, repeated 3, continuous 4, max 8; `null` if online <30 s. Weekly trend = mean per Monday-based week. Planned: versioned, explainable deductions, 14-day rolling score, disputes (build plan).

## 5. State machines

### 5.1 SOS (SAH-7, FR-SOS-1/2/4/5, AC-SOS-4/5)

Android stores a versioned, fsynced journal under `noBackupFilesDir`. Each emergency contains UUID, local SQLite id, kind, trigger, deadline (wall time, elapsed time and boot count), contact snapshot and optional fix with timestamp and nullable accuracy. The same UUID keys the unit clip queue. SQLite mirrors pending, cancelled, unknown, sent or failed. The unit never gates SMS.

```mermaid
stateDiagram-v2
  [*] --> COUNTDOWN
  COUNTDOWN --> CANCELLED: phone cancel
  COUNTDOWN --> DISPATCHING: expiry or Send now
  DISPATCHING --> DISPATCHED: initial attempts recorded
  CANCELLED --> [*]
  DISPATCHED --> [*]
```

One lock protects the transitions. A second trigger returns the active incident. Manual countdown is 10 s, others 30/45/60 s. Recovery uses elapsed time within a boot and the original wall deadline after reboot. More than 30 minutes late requires a driver decision before further initial submissions. Watch cancellation remains disabled (ADR-020).

Dispatch freezes one GSM-7 body. Each recipient moves from QUEUED to durable SUBMITTING before the modem call. Missing evidence after restart means UNKNOWN with no automatic repeat. All parts require sent OK for SENT and successful delivery PDUs for DELIVERED. One persisted second attempt is allowed after explicit failure (30 s) or missing delivery after SENT (60 s). DISPATCHED alone proves no delivery. A composer remains UNKNOWN. Acknowledgements, coordinated cloud sends and retraction remain planned (ADR-013).

Native cleanup removes contacts, coordinates and body at end + 24 h or first execution after a scheduling restriction. Delete all data clears the journal. See `app/docs/VALIDATION.md` for pending device evidence.

### 5.2 Pairing
```mermaid
stateDiagram-v2
  [*] --> Unpaired
  Unpaired --> QRScanned: scan QR (ssid,psk,url,ble,token,V)
  QRScanned --> Authing: BLE connect + write auth
  Authing --> Paired: token accepted (HMAC)
  Authing --> Unpaired: rejected / mismatch (health.contract)
  Paired --> Unpaired: forget / token rotated
```
Unit side: `AuthGate.authed` true for 300 s after the last accepted write (TTL; `touch` on writes); `--ble-open` forces always true (**running on the Pi today**).

### 5.3 BLE link (`app/src/pi/ble/types.ts` `BleState`)
`idle → scanning → connecting → online ⇄ offline`; reconnect by remembered address; >3 s with no notify = stale; while online no HTTP polls; offline falls back to HTTP poll at 1 Hz; trip ends after 60 s offline; crash detection stays armed.

## 6. Auth boundaries

| Boundary | Today | Planned |
|---|---|---|
| Phone→unit BLE | `auth` write of token `K`; rejected writes get ATT insufficient-authentication; dev open mode skips | pairing window by button, one owner, revoke, encrypted BLE |
| Phone→unit HTTP | `Authorization: Bearer <token>` on incident endpoints; debug endpoints open | same + Wi-Fi only for video |
| Phone→cloud | relay v1: `Authorization: Bearer <RELAY_API_KEY>` (embedded in APK, extractable, accepted for prototype) + `X-Install-Id` UUID | per-install secret (anonymous install auth); contacts verified by phone OTP; no shared key in the APK |
| Cloud→3rd parties | n/a | FCM service account and SMS API key in Secret Manager |
