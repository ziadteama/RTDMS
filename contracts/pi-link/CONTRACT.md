# Pi ↔ phone link contract (version 1.9)

Single source of truth for the Sahi app (`app/`) and the Pi runtime (`pi/`). Design rationale:
`Subsystems/Phone-Pi Link.md`. **Owner: the coordinator.** Neither side edits this directory
directly: propose a change as a CR on the coordination board (`~/RTDMS-coord/BOARD.md`), wait for
the other side's ACK, and the coordinator merges it and bumps the version below.

Payloads are compact JSON (UTF-8, no whitespace). Schemas: `schemas/<name>.schema.json`. Golden
examples: `fixtures/<name>.json`. `validate.py` checks every fixture against its schema and the
notify size budget; both sides must also validate their own fixtures in their own test suites.
Field names match `app/src/pi/types.ts` where a field already existed.

## Transport split

| Link | Carries | Used |
|---|---|---|
| **BLE** (Pi = GATT peripheral, phone = central) | everything in the table below | whole trip |
| **Wi-Fi** (Pi = access point, no internet, HTTP on port 8080, incidents on 8081) | `/stream.mjpg` (8080), `/incidents*` clip and data (8081) | only while Live / Calibrate is open or a clip downloads |

BLE is the control and safety path. The phone must be able to arm crash detection, receive alerts
and send `incident` without Wi-Fi ever being up. For a video session the phone simply joins the
Pi's access point using the credentials from the pairing QR; no BLE command is needed for that.

## GATT layout

> [!warning] One service only
> `models/physiology/src/dms_physiology/garmin_receiver.py` documents that `bless` 0.2.6
> advertised the first service and **dropped a second service** from the GATT table (2026-11-08),
> and the Garmin watch needs the advertised 16-bit UUID. Therefore all phone characteristics live
> in the **existing service** `0000fff0-0000-1000-8000-00805f9b34fb`, next to the Garmin RR
> characteristic `1375193a-7edb-4a34-b3f2-18130239c8a8`. If the Pi's spike (P1) shows two services
> work, a CR may split them. Until then: one service.

Phone characteristics: base `1375193a-7edb-4a34-b3f2-1813023900NN` (NN below). Names and sizes:

| NN | Name | Properties | Payload schema | Rate / rule |
|---|---|---|---|---|
| 01 | `alert` | notify, read | `alert` | immediately on every change plus a **1 Hz** keep-alive (v1.2; was 5 Hz); **only input to the phone's alert output** |
| 02 | `status` | notify, read | `status` | **1 Hz** and only when a field changed beyond a deadband, plus a 5 s keep-alive (v1.2; was 2 Hz); the slimmed `/status` |
| 03 | `physio` | notify, read | `physio` | on each new beat window, at most 1 Hz |
| 04 | `settings` | read, write | `settings` | write takes any subset; read returns the full object |
| 05 | `command` | write | `command` | result comes back on `result` |
| 06 | `result` | notify | `command_result` / `incident_response` | one notify per `command` or `incident` write |
| 07 | `incident` | write | `incident_request` | phone writes on crash or manual SOS; result on `result` |
| 08 | `clock` | write | `clock` | phone writes its wall clock (ms) on every connect |
| 09 | `auth` | write, read | `auth` (write), `auth_result` (read) | first write after connecting; nothing else works until accepted (v1.8, §Pairing) |
| 0a | `health` | read | `health` | long read (≤ 512 B) |
| 0b | `watch_alert` | notify, read | 2 bytes binary (not JSON): `[pattern index 0–4 in AlertPattern order, uint8 seq]` | for the **Garmin watch**, not the phone: on change plus a 5 s keep-alive (v1.3) |
| 0c | `pairing` | read | `pairing` | readable **without** authentication; contract, `unowned`/`owned`, window open, seconds left, nothing identifying (v1.8) |

Rules:
- Notify payloads (`alert`, `status`, `physio`) stay ≤ **240 bytes** (MTU 247 − 3 B header,
  with margin). The phone requests MTU 247 on connect and falls back to the default MTU with the
  same payloads if refused (the budget above still fits: the Pi truncates `reasons` first).
- Unknown JSON fields are ignored on read (forward compatibility). Missing required fields mean
  the payload is dropped, never guessed (existing app rule: parse failures give `null`).
- All write characteristics use write-with-response. The Pi answers a rejected write with an
  ATT error (`org.bluez.Error.NotAuthorized` with bless) until `auth` succeeds.
- **Without an owner session (v1.8)** only `pairing`, `auth`, `watch_alert` and the Garmin RR
  characteristic work. Reads of `alert`, `status`, `physio`, `settings`, `health` return an
  **empty value** (treat it as "not authenticated", never as data) and nothing is notified on
  them or on `result`.
- The Pi keeps advertising after a phone disconnects. The phone reconnects by remembered address.
- **Garmin first:** the Pi runtime must not delay the Garmin RR stream for phone traffic. The Pi
  rate-limits phone notifies if the Garmin loss rate rises (budget gate in P6).

## Time (v1.3)

Two clocks, two jobs:

- **Phone = what time it is.** Every payload `t` (BLE and HTTP) is **UTC epoch seconds (float, ms
  precision) in phone time**: `(pi_monotonic_ms − clock_offset_ms) / 1000`, where
  `clock_offset_ms = pi_monotonic_ms_at_write − phone_ms`. Optional `t_src` says where it came from:
  `"phone"`, or `"pi"` (the Pi's wall clock, used only before any `clock` write). Time zones are a
  display concern on the phone; no payload carries one.
- **Pi monotonic = how long, and which came first** (fusion, frames, heart rate, incidents). It never
  jumps and keeps working when the phone is away.
- The phone writes `clock` on every connect **and every 60 s** while connected. The Pi keeps the
  smallest offset of the last 10 writes (min filter: the write that waited least in the BLE stack)
  and, once per boot, sets its system clock from the phone if it is off by more than 2 s.
- The phone uses payload `t`, not its own arrival time, for trip events, heart-rate samples and
  incident alignment.

## Pairing

*Rewritten in 1.8. The QR format is unchanged; the meaning of `K` changed.*

### Two secrets

| Secret | Who creates it | Where it lives | Used for |
|---|---|---|---|
| **Setup code** | the unit, at first start | unit (`setup_code`, mode 0600) and the printed label | claiming an unowned unit, deriving the Wi-Fi password |
| **Owner secret** | the phone, at claim time | phone secure storage; the unit keeps only its SHA-256 (mode 0600, atomic write) | every later BLE session and HTTP request |

- Setup code: exactly 16 characters of `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (no `0 O 1 I`). The label
  also shows it as `XXXX-XXXX-XXXX-XXXX` for typing. Before use, **remove dashes and uppercase it**.
- Owner secret: **32–64 characters** of `A-Z a-z 0-9 _ -`, from a cryptographic random generator
  (32 random bytes as unpadded base64url gives 43). The unit never sends it.

### QR

The QR (schema `qr`, encoded as the standard Wi-Fi QR with extra fields):

```
WIFI:T:WPA;S:<ssid>;P:<psk>;U:<url>;B:<ble name>;K:<setup code>;V:1;;
```

`V` stays `1` (same layout). If `health.contract` differs from the app's, the app shows a
"Pi software mismatch" state and keeps only what is compatible (never guesses).

### Wi-Fi password from the setup code

A phone that got the code by typing has no QR, so it computes the password:

```
code = typed.replace("-", "").upper()                      # 16 ASCII characters
mac  = HMAC-SHA256(key = code, message = "Sahi-WiFi-v1")   # both as ASCII bytes
psk  = base64url(mac)[0:24]                                # alphabet A-Z a-z 0-9 - _
```

Test vector (`fixtures/wifi_psk.json`, checked by `validate.py`): typed `abcd-2345-efgh-6789`
→ code `ABCD2345EFGH6789` → psk `FhAbxExSR_QXXeDGwwFyyx4a`. With typed pairing, ssid
`RTDMS-Pi`, BLE name `RTDMS-Pi` and URL `http://10.42.0.1:8080` are the contract defaults.

### Pairing window

Claiming works only while a window is open. A window opens **only** by a press of the unit's
pairing button or by `rtdms-pair --open-window` on the unit. It lasts **60 s** and closes on
success, timeout or restart; pressing again does not extend it. It never opens by itself, not even
on an unowned unit, and never opens on an owned unit.

The phone reads `pairing` (0c, no authentication) to show the state:
`{"contract":1,"state":"unowned","window_open":true,"seconds_left":60}`.

### Claim

1. Connect, read `pairing`; if `unowned` and no window, ask the driver to press the button.
2. Generate the owner secret and **store it before writing**.
3. Write `auth` (fixture `auth_claim`):
   `{"token":"<setup code>","claim":true,"owner_secret":"<secret>","contract":1}`.
4. Read `auth` until there is no `pending` (schema `auth_result`):
   `{"seq":3,"ok":false,"pending":true}` → `{"seq":3,"ok":true}` or
   `{"seq":3,"ok":false,"reason":"…"}`. `seq` changes when a new attempt replaces the result
   or when the session resets.
5. `ok:true` means owned **and** this session is authenticated. Later connections write
   `{"token":"<owner secret>","contract":1}`.

While a request is `pending`, further `auth` writes get the ATT error and do not change the result.

Read the auth result after an accepted write. A well-formed claim can be refused after the
ATT write succeeds. A claim during another device’s active owner session is rejected at ATT level.
If the session ends before the result is read, try the owner secret. It works if the claim succeeded.

| `reason` | Meaning |
|---|---|
| `window_closed` | no window: press the button and retry |
| `wrong_code` | wrong setup code. On a normal (non-claim) write: the secret is not the owner's (or the unit is unowned): read `pairing` |
| `owned` | the unit already has an owner |
| `rate_limited` | 5 wrong codes: the window closed; open a new one |
| `bad_request` | malformed payload (also the ATT error), an unknown field, or the unit could not save |

### Forget and reset

- **Forget** (owner): authenticated `command` `{"cmd":"forget_owner"}`. No `result` notify follows:
  read `auth`; `ok:true` without `pending` means ownership is cleared and there is **no session**.
  No window opens. Incidents stay on the unit but are hidden from every later owner.
- **Lost phone:** hold the button **10 s**. Ownership is cleared, the previous owner's **video clips
  are deleted** (incident metadata and data rows stay on the unit, unreachable over BLE or HTTP),
  and a 60 s window opens.
- Both take effect at once: the old secret fails on BLE and HTTP, open sessions and running
  streams or downloads end.
- A new owner never sees a previous owner's incidents.

### Sessions and what BLE cannot do

BlueZ supplies a device identity for each GATT read and write. The Pi binds the owner session
to the device that authenticated. Other devices cannot use that session for reads or writes.
They may connect or leave without ending it. The owner's disconnect ends it, and another
device that proves ownership takes over the one active session. Failed takeover attempts leave
the current session active. The session also expires 300 s after the last accepted write
(the 60 s `clock` write keeps it alive).

- Garmin RR writes and `watch_alert` reads and notifications work in either connection order.
  A peer counts as the watch for notifications after it sends a valid Garmin RR packet on
  that connection. The Pi forgets this recognition when the peer disconnects.
- BlueZ broadcasts a notification to all subscribers. The Pi sends owner data only while the
  owner is connected alone or with one recognised watch. Other connected devices cause the
  Pi to withhold private notifications. The owner can still read and write to the Pi and
  should poll the readable characteristics while notifications are withheld. `result` is
  notify-only, so command and incident results may not arrive until a retry when the
  notification path is available. Incident reporting also has the authenticated HTTP fallback.
- Missing request identity blocks protected reads and writes. Loss of the BlueZ connection
  monitor ends the session and blocks protected access and notifications. Restart the Pi service
  to restore its connection monitor. `auth_result` is public and holds no secret.
- The BLE link is unbonded and unencrypted. Peer checks prevent a second phone inheriting the
  owner's read/write session. They offer no protection against radio eavesdropping. Garmin RR
  does not authenticate a watch, so a peer posing as a watch may receive broadcasts.
  Broadcast decisions use the connection events BlueZ has reported so far.

### Upgrading from 1.7 and earlier

The old `token` file is deleted and never becomes an owner secret or setup code; the Wi-Fi password
changes to the derived one. **Every already paired phone must pair again, once**, with the new label
or QR (`rtdms-pair`). Incidents recorded before the upgrade are hidden from the new owner.

## Capabilities (replaces HTTP 404 feature hiding)

The `health` payload's `models` map says which parts run. The app hides a feature when the
matching key is absent or `off`/`error`. It no longer infers support from `404`s.

## Incident flow

1. Phone detects a crash (or manual SOS) and writes `incident` with `t_crash` (phone wall clock,
   ms), `g_peak`, location and a `client_id` (UUID, makes retries idempotent).
2. The Pi maps `t_crash` onto its ring buffer using the offset from the latest `clock` write
   (offset = Pi time at write − `phone_ms`), keeps ≥ 20 s, and answers on `result` with the
   incident id. A repeated `client_id` returns the same id.
3. The phone keeps retrying the `incident` write (with backoff) until it gets a `result`, and
   falls back to HTTP `POST /incident` if Wi-Fi is up. **Crash detection and SMS/call never wait
   on any of this** (they use the phone's own sensors and cellular).
4. Wi-Fi session: `GET /incidents` (list of `incident_item`), `GET /incidents/<id>/clip.mp4`,
   `GET /incidents/<id>/data.jsonl`, `GET /incidents/<id>/meta.json`. `clip_ready` is false until
   `clip.mp4` exists.

## Phone eye calibration (v1.1)

The phone can calibrate the driver's eyes with its own front camera (guided flow in the app, same
MediaPipe landmarks and EAR formula as `models/face/src/dms_face/metrics.py`). Raw phone EAR does
not transfer to the Pi's camera (different angle, lens, distance), so the Pi uses **only the
ratio**:

- Payload: `phone_calibration` (schema + fixture). Sent as the JSON body of HTTP `POST /calibrate`,
  or over BLE as `command` `{"cmd":"calibrate","profile":{…}}`. An empty body / no `profile` keeps
  the old behaviour (start the Pi-camera run).
- The Pi rejects `quality: "poor"` and `ear_open - ear_closed < 0.04` (same gate as
  `build_profile`), answering HTTP 400 / a failed `command_result` with the reason, and keeps the
  previous profile.
- On accept: the Pi stores `closed_ratio` in the driver profile, sets
  `ear_closed = closed_ratio × ear_open` using its **own** `ear_open` (calibrated or default, then
  adapted by `BaselineAdapter`), and recomputes `ear_closed` whenever the baseline adapts (floor
  `closed + 0.05` unchanged). Gaze and head-pose values are kept (they come only from the Pi-camera
  "driving position" run).
- Status: `drowsiness.message = "calibrated (phone)"`, `calibrated: true`, `calibration: "ok"`.

## Settings and health additions (v1.8 and v1.9)

- `settings.category_sensitivity` (optional): `drowsiness`, `distraction`, `phone`, and
  `drinking`, each `low` / `normal` / `high`. Writes merge only the named categories. An
  unknown category or level rejects the entire settings write. Reads omit the map until set.
- `normal` keeps the original onset. `low` requires 500 ms more continuous evidence after
  a drowsy, distracted, call, or texting flag. For inputs reporting phone confidence and
  sustained duration, the minimum duration is 800 ms on `low`, 300 ms on `normal`, and
  200 ms on `high` at the same confidence threshold. On the production camera,
  `high` also accepts continuous phone-at-ear scores above 0.5 for at least 1.2 s.
  Missing or stale inputs clear continuous evidence. The shorter phone-at-ear window also
  clears after gaps greater than 500 ms. Drowsiness and distraction have no earlier validated
  onset signal, so `high` uses the normal onset.
  Emergency and MAX decisions bypass sensitivity.
- The production held-object flag combines cup and food scores, so neither drinking nor eating
  raises a Pi alert. Drinking sensitivity and legacy `sensitivity` remain stored settings.
- `settings.paused` (optional boolean, FR-DRV-5): an authenticated owner writes
  `{"paused":true}` to pause Pi alerts and the buzzer or `{"paused":false}` to resume.
  Read `settings` back to confirm. The Pi returns `"paused":false` after restart, ownership
  change, or 600 s without the authenticated owner session. Session expiry starts this timer
  even if the BLE connection remains open. Re-authentication before the deadline keeps the
  pause active. The app continues its own crash detection and SOS and can still submit
  authenticated `incident` requests over BLE or HTTP. Submitting an incident records it.
- `health.software_version` (string), `health.capabilities`, and `health.ble_open` (present
  and `true` only in development open mode). Capabilities are `pairing_v2`, `range_clips`,
  `category_sensitivity`, and `paused`. There is no `ota`. To stay within 512 B the Pi drops
  unavailable physiology diagnostics first, then optional system statistics and diagnostics.

## HTTP (Wi-Fi) endpoints that remain

| Method | Path | Notes |
|---|---|---|
| GET | `/stream.mjpg` | unchanged (`models/distraction/scripts/stream.py`): MJPEG, ~640 px, q70, ≤ 10 fps, encodes only while a viewer is connected |
| GET | `/incidents`, `/incidents/<id>/{clip.mp4,data.jsonl,meta.json}` | as above |
| POST | `/calibrate` | empty body = Pi-camera run; `phone_calibration` body = apply the phone ratio (see above) |
| POST | `/incident` | same body as `incident_request`, response `incident_response`; BLE fallback only |

**Authentication (v1.8).** Every route on every server the runtime starts (8080 camera, 8081
incidents, 8090 debug), including the stream and incident files, needs
`Authorization: Bearer <owner secret>`, else `401`. An unowned unit answers `401` to everything.
Tokens in the query string are not accepted. `POST /vehicle` (simulator input that can report a
crash) is `404` unless the runtime was started with `--simulator`, which the service units cannot
use. `GET /status`, `/alert`, `/physio`, `/health` and `POST /test_alert` remain for debugging and
the mock Pi, with the same payloads as their BLE counterparts; the app uses BLE for them.

**Resuming a clip (v1.8).** `GET /incidents/<id>/clip.mp4` sends `Accept-Ranges: bytes` and a strong
`ETag`, and supports **one** range: `206` with `Content-Range`, or `416` with
`Content-Range: bytes */<size>` (also for multiple ranges or repeated `Range` fields, regardless of casing). Resume with `Range: bytes=<have>-` and
`If-Range: <etag>`; if the clip changed the answer is `200` with the whole file, so restart it.
`incident_item` adds `size_bytes` (when `clip_ready`) and `expires_at_ms` (phone-time epoch ms,
only when known; today retention is by count, so it is normally absent). `clip_state` is
`pending` (being recorded or converted: ask again later), `ready`, or `unavailable` (there will
never be a video, for example no camera frames). Without it, an older unit's `clip_ready: false`
means "not known".

## Version history

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-21 | First version |
| 1.1 | 2026-11-22 | Additive: `phone_calibration` payload (POST /calibrate body, `command.profile`) |
| 1.2 | 2026-11-22 | Pi efficiency (CR-BLE-RATES): slower notify cadence, send on change. No layout or schema change. The phone treats more than 3 s without any notify as stale (was 1 s) and, while BLE is online, sends no HTTP polls (HTTP fallback poll is 1 Hz) |
| 1.3 | 2026-11-23 | CR-CLOCK-PHYSIO: one time model (§Time; `t_src`; `clock` every 60 s); `physio` drops `fatigue_probability`, adds `worn`, `hr_baseline_bpm`, `hr_delta_bpm`, `hr_trend_bpm_per_10min` (`quality` = heart-rate stream quality); `alert.emergency` (`"unresponsive"`); `health.physio_diag` (incl. watch alert round-trip p50/p95); characteristic 0b `watch_alert` for the Garmin watch |
| 1.4 | 2026-11-23 | Additive (CR-CALIB-STEP): `status.calibration_step` (`waiting_face` / `countdown_open` / `open` / `countdown_closed` / `closed`) and `calibration_left_s` while the unit calibrates, so the phone follows the unit's run instead of its own timers |
| 1.5 | 2026-11-23 | Additive (CR-ALERT-POLICY): `alert.episode` — the Pi's alert policy turns per-frame decisions into stable episodes (one alert at a time by priority, held 3 s after its cause clears, cooldown before the same alert restarts, silent while calibrating). Phone and watch start sound / voice / vibration once per episode or escalation, never per notify |
| 1.6 | 2026-12-21 | Additive (CR-PHYSIO-ACK-AGE, Linear SAH-14): `physio.ack_age_s` (number ≥ 0 or null, seconds since the watch's last "I'm OK"). The Pi and app already sent and read it; the schema now allows it. Informational only: watch cancel is disabled (ADR-020) |
| 1.7 | 2026-12-23 | Additive (CR-VEHICLE-CRASH; numbered 1.6 on its branch, renumbered at merge, user-approved 2026-12-02): `alert.emergency` may be `"crash"` — a collision reported by the vehicle side (`POST /vehicle` with `"crash": true`; the CARLA simulator today) makes fusion raise `max` with `emergency: "crash"` while the report is fresh (3 s). The phone starts its crash SOS (countdown, then the SOS messages) once per emergency episode, as for `"unresponsive"`. Older apps ignore the unknown value. `health.contract` stays 1 (no layout change) |
| 1.8 | 2026-12-23 | Secure pairing and network protection (FR-UNT-1/2/5/6, FR-CLP-1/3): setup code + phone-made owner secret, button/CLI pairing window, characteristic 0c `pairing`, readable `auth` (`auth_result`), claim, `forget_owner`, Wi-Fi password derivation, no data without a session, bearer auth on all HTTP routes, `/vehicle` off by default, Range resume, `incident_item.size_bytes` / `expires_at_ms`, `settings.category_sensitivity`, `health.software_version` / `capabilities` / `ble_open`. Wire additions only and `health.contract` stays 1, but **behaviour changes: paired phones must pair again and clients must authenticate before reading** |
| 1.9 | 2026-12-23 | Additive: volatile `settings.paused` and `paused` capability (FR-DRV-5), category onset sensitivity, BlueZ peer-bound authorization and guarded notifications, and duplicate Range rejection (FR-CLP-3). `health.contract` stays 1. |

## Open questions for the spike (P1) and first integration

1. Does `bless` on the Pi's BlueZ 5.82 keep the Garmin characteristic and the ten phone
   characteristics working in one service, with the watch and a phone connected at once?
2. What MTU and connection interval does Android grant in practice? (`status` payload size
   assumes 247.)
3. Does the Wi-Fi access point on 5 GHz leave the Garmin loss rate unchanged?

Results go into `Subsystems/Phone-Pi Link.md` (Results). A failed question opens a CR.
