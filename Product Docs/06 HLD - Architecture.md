---
title: "06 HLD - Architecture"
tags: [product-docs, architecture, hld]
status: draft
owner: unassigned
created: 2026-12-21
sources: [app/docs/ARCHITECTURE.md, Report/03 Methodology/3.1 System Architecture.md, contracts/pi-link/CONTRACT.md, contracts/sos-relay/CONTRACT.md, Subsystems/Sahi 1.0 Build Plan.md, Subsystems/Sahi 1.0 Astra Consult 2026-12-21.md, Subsystems/Pi Runtime.md, pi/src/rtdms_pi/, app/src/]
---

**Purpose:** High-level design of the whole Sahi system: unit, watch, phone app and the planned cloud SOS service.
**Audience:** engineers, reviewers, supervisor, anyone integrating a part.
**How to keep it current:** update when a contract version, port, or the cloud design changes. Anything marked *(planned)* moves to "built" only after a commit that implements it. Detail lives in the linked notes; do not copy it here.

Related: [[07 LLD - Data Model]] · [[08 API and Integration Specs]] · app detail [app/docs/ARCHITECTURE.md](../app/docs/ARCHITECTURE.md) · project-1 architecture [[3.1 System Architecture]].

## 1. System context

```mermaid
flowchart LR
  Driver((Driver))
  Contact((Emergency contact))
  subgraph Car
    Unit["Sahi unit<br/>Pi 5 + Hailo + IR camera + buzzer"]
    Watch["Garmin watch<br/>(PoC wearable)"]
    Phone["Sahi app<br/>Android phone"]
  end
  Cloud["Sahi cloud SOS service<br/>(planned)"]
  FCM[("FCM push<br/>3rd party")]
  SMSP[("SMS provider<br/>3rd party, planned")]
  Maps[("Google Maps<br/>hand-off only")]
  Carrier[("Cellular network<br/>phone's own SMS")]
  Driver --- Unit
  Unit <-->|"BLE GATT (all control + alerts)<br/>Wi-Fi AP only for video/clips"| Phone
  Watch -->|"BLE: RR intervals, ACK"| Unit
  Unit -->|"BLE: watch_alert 0b"| Watch
  Phone -->|"HTTPS"| Cloud
  Cloud --> FCM --> ContactPhone["Contact's phone"]
  Cloud --> SMSP --> ContactPhone
  Phone -->|"SMS via SmsManager"| Carrier --> ContactPhone
  ContactPhone --- Contact
  ContactPhone -.->|"open location"| Maps
```

Boundaries that are true today: the Pi never talks to the internet; the phone is the only bridge to the outside; trips, biometrics and footage stay on the phone and unit (decision 2026-12-21). Only SOS data (driver name, contacts' numbers, one location, kind, time) is allowed to go to the cloud.

## 2. Containers

```mermaid
flowchart TB
  subgraph UNIT["Unit (Raspberry Pi 5)"]
    CAM[Camera + stream.py<br/>MediaPipe, YOLO26n, v2 action nets<br/>:8080 /stream.mjpg /status /calibrate]
    FUS[fusion decide + AlertPolicy<br/>+ EmergencyMonitor]
    RT[pi/ runtime rtdms_pi<br/>per-frame loop]
    BUZ[GPIO buzzer + vibration]
    BLE[BLE GATT server bless<br/>service fff0, chars ..01-..0b]
    INC[Incident ring 25 s + IncidentStore<br/>HTTP :8081 temp / :8090 debug]
    PHY[Garmin RR receiver<br/>models/physiology]
    CAM --> RT
    PHY --> RT
    RT --> FUS --> RT
    RT --> BUZ
    RT --> BLE
    RT --> INC
  end
  subgraph PHONE["Sahi app (Expo/RN + Kotlin sahi-native)"]
    TR["Transport: BLE first, HTTP fallback<br/>(linked-transport, ble-link, poller)"]
    LIVE[(useLive memory)]
    MON[monitor: GPS fg service + IMU 100 Hz]
    CRASH[crash detector pure TS]
    UNR[unresponsive monitor]
    SOS[emergency + sos-channels + incident queue]
    ALR[alert engine voice/haptics]
    TRIP[trip recorder + score]
    STORE[(SQLite sahi.db + KV<br/>SecureStore)]
    TR --> LIVE --> ALR
    MON --> CRASH --> SOS
    LIVE --> UNR --> SOS
    LIVE --> TRIP --> STORE
    SOS --> STORE
  end
  subgraph CLOUD["Cloud SOS service (planned)"]
    API[Cloud Run API]
    PG[(Postgres)]
    Q[[Cloud Tasks queue]]
    W[send workers]
    API --> PG
    API --> Q --> W
  end
  BLE <-->|GATT| TR
  INC -->|"HTTP via Pi AP"| TR
  SOS -->|"HTTPS v2 (planned)"| API
  W --> FCM2[(FCM)]
  W --> SMS2[(SMS provider)]
  SOS -->|"SmsManager"| CELL[(Carrier)]
```

### 2.1 Unit (`pi/`, `models/`, `fusion/`)
- Pipeline: camera → face mesh / distraction models → `dms_fusion.decide()` → `AlertPolicy` (stable episodes: hold 3 s, per-pattern cooldown, silent while calibrating) → buzzer + BLE `alert`. Fusion owns alert decisions; models emit scores + quality only.
- `EmergencyMonitor` (fusion/emergency.py) produces `alert.emergency = "unresponsive"` — see [[07 LLD - Data Model]] §4.3.
- Services/ports are in §6 (inconsistent today).
- Pi performance rule: everything runs concurrently; budgets are validated with all models running.

### 2.2 Watch
Garmin FR265 is the **proof-of-concept** wearable and wrist vibration, not the product (memory: keep model inputs vendor-agnostic). Watch → unit: RR stream on the Garmin characteristic in the same GATT service; unit → watch: 2-byte `watch_alert` (char 0b). The watch's "I'm OK" appears to the unit as `physio.ack_age_s`.

### 2.3 Phone app (`app/`)
- **Transport layer:** BLE (GATT) first; HTTP polling on the Pi's Wi-Fi AP as fallback (1 Hz; BLE online ⇒ no HTTP polls; stale = >3 s without notify). Wi-Fi is joined only for live view / calibration / clip download. `PiTransport` abstraction + demo/mock transports. Detail: `app/src/services/ble-link.ts`, `app/src/pi/linked-transport.ts`.
- **Monitor / crash detector:** foreground location service + `sahi-native` IMU at 100 Hz; `detectCrash` runs every 500 ms (a valid crash can take over 8 s to confirm; astra C4); phone-only, independent of the unit link.
- **SOS:** `triggerSos(kind)` → incident row + incident-queue write to the unit → full-screen countdown (`/sos`) → `runEmergency` → parallel channels. Today the channels are WhatsApp relay + link-free SMS (code not yet migrated); planned: phone SMS (primary) + cloud (SMS + push, second), one coordinated send per contact. Known defects C1–C2 (countdown tied to a mounted screen; composer launch counted as success) are listed in [[04 PRD - SRS]] §4. 
- **Storage:** SQLite (`sahi.db`, KV) and Android Keystore (SecureStore) — [[07 LLD - Data Model]].

### 2.4 Cloud SOS service *(planned — not built)*
Per [[Sahi 1.0 Build Plan]] and [[Sahi 1.0 Astra Consult 2026-12-21]]: rebuild `relay/` (Node/TS, keep Docker/validation/tests, drop Baileys/WhatsApp) on Cloud Run + managed Postgres + Cloud Tasks queue + Secret Manager; direct FCM HTTP v1 (app adds `expo-notifications`); commercial SMS provider chosen after Egyptian carrier tests; anonymous install auth; phone OTP for contacts who enrol. Emergency records: idempotent ids, separate SMS and push jobs, delivery and acknowledgement as separate states, coordinates deleted after 24 h. API draft: [[openapi/sos-service-v2.yaml]].

**Decided 2026-12-21:** OD-1 closed: the phone's own SMS is primary, cloud SMS + push second, deduplicated per contact ([[ADR-013 SOS by SMS plus push no WhatsApp]]). OD-2 closed: 30 s crash countdown, 10 s manual (code default 45 s until the issue "Set the SOS countdown to 30 seconds" lands). Cloud: Cloud Run + Postgres reusing `relay/` ([[ADR-018 Cloud Run plus Postgres reusing relay]]); push carries the alert only ([[ADR-019 Alert-only push]]).

## 3. Data flows

### 3.1 Drowsiness alert (unit-local; phone is a mirror)
```mermaid
sequenceDiagram
  participant C as Camera/face model
  participant R as pi runtime
  participant F as fusion + AlertPolicy
  participant B as Buzzer
  participant P as Phone (BLE)
  participant W as Watch
  C->>R: frame metrics (EAR, PERCLOS, closure_ms)
  R->>F: decide(snapshot)
  F-->>R: pattern + episode (held 3 s, cooldown)
  R->>B: buzzer pattern (no phone needed)
  R-->>P: notify alert {pattern, episode, reasons}
  R-->>W: notify watch_alert [idx, seq]
  P->>P: voice + haptics once per episode/escalation
  P->>P: trip event, score input
```
The unit's buzzer path never depends on the phone; the phone only starts sound once per episode (`episode`, contract v1.5).

### 3.2 Crash SOS
```mermaid
sequenceDiagram
  participant M as Phone monitor (IMU+GPS)
  participant S as emergency.ts
  participant U as Unit
  participant D as Driver
  participant CH as Channels
  participant Ct as Contacts
  M->>S: CrashEvent (armed, ≥4 g, stopped, still)
  S->>S: incident row outcome=pending
  S-->>U: incident write (BLE) → keep ring ≥20 s (retry queue)
  S->>D: /sos countdown (full-screen, notification)
  alt driver cancels "I'm OK"
    D->>S: cancel → outcome=cancelled
  else expiry or "Send now"
    S->>CH: location (≤5 s) then parallel dispatch
    CH->>Ct: phone SMS (GSM-7, no URL) + delivery reports
    CH-->>Ct: cloud SMS + FCM push (planned)
    CH-->>S: per-contact status
  end
```
Crash detection, SMS and the countdown never wait on the unit or the cloud.

### 3.3 Unresponsive-driver SOS
Unit: eyes closed ≥ 8 s → alarm at MAX, wait for a response (10 s watch worn, 20 s camera only, 5 s if HR clearly abnormal at good quality) → `alert.emergency="unresponsive"` over BLE → app `startUnresponsiveMonitor` fires `triggerSos('unresponsive')` once per episode unless another SOS is pending → same countdown/dispatch as 3.2. The countdown is the driver's last chance to cancel, on the phone. Watch "I'm OK" cancel (`watch-ack-cancel.ts`) is disabled until an authenticated wearable identity bound to one incident exists ([[ADR-020 Watch cancel disabled until authenticated]]).

### 3.4 Clip retrieval
Phone writes `incident` (BLE) → unit maps `t_crash` onto its ring with the clock offset, saves `clip.avi`, transcodes to `clip.mp4` (`clip_ready`) → phone later joins the unit's Wi-Fi AP (credentials from the QR, bound to that network only — *planned*: Wi-Fi only for video) → `GET /incidents`, `/incidents/<id>/clip.mp4`, `data.jsonl` (bearer token). Footage never leaves phone↔unit.

### 3.5 Pairing
Unit generates token `K` once (file `token`, 0600) and Wi-Fi PSK → QR `WIFI:…U:…;B:<ble name>;K:<token>;V:1;;` shown by CLI/setup page → app scans, stores token in SecureStore, ble name in settings → BLE connect → first write `auth {token}` (HMAC compare; 300 s TTL refreshed by authenticated writes) → `clock` write → all other writes accepted. **Dev open mode** (`--ble-open`) skips this; it is what runs on the Pi today. Planned: pairing window opened by a button, one owner, revoke ([[Sahi 1.0 Build Plan]]).

## 4. Hosting topology

| Node | Runs | Network |
|---|---|---|
| Pi 5 | models, fusion, pi runtime, BLE server, Wi-Fi AP `10.42.0.1`, ports in §6 | AP has no internet |
| Phone (Android) | app, sahi-native, SQLite, Keystore | BLE to unit, cellular/Wi-Fi to cloud |
| Cloud *(planned)* | Cloud Run (API + workers), managed Postgres, Cloud Tasks, Secret Manager | HTTPS public |

## 5. Trust and third-party boundaries

| # | Boundary | Crosses | Protection today → planned |
|---|---|---|---|
| TB-1 | Phone ↔ unit BLE | alerts, settings, commands, incident | token `auth` write (dev open mode bypasses) → pairing window + one owner |
| TB-2 | Phone ↔ unit Wi-Fi AP | MJPEG, clips | WPA2 PSK + bearer token on `/incidents*` |
| TB-3 | Watch ↔ unit | RR, ACK, watch_alert | BLE bond (Garmin side) |
| TB-4 | Phone ↔ cloud | SOS payload, contacts | relay v1: bearer key in APK + `X-Install-Id` → v2: install auth + OTP |
| TB-5 | Cloud ↔ FCM | push payload: alert only (emergency id, generic title); name and location fetched after sign-in ([[ADR-019 Alert-only push]]) | Google; data minimised |
| TB-6 | Cloud ↔ SMS provider | contact number + text | provider; Egypt carrier behaviour untested |
| TB-7 | Phone → Google Maps | location, user-initiated | link/intent only; Maps gets nothing from our servers |
| TB-8 | Phone → carrier | SMS text incl. coordinates | carrier sees plain SMS |

Egyptian regulation of automated emergency messages is not a constraint (decision 2026-12-21). Privacy: coordinates deleted within a 24 h hard maximum including queues and logs (assumption — confirm); coordinate-free metadata 30 days; no trips/biometrics/footage to cloud.

## 6. Pi services and ports (reconciled)

| Port | Process | Serves | Source |
|---|---|---|---|
| 8080 | `stream.py` (`--stream-port 8080`) | `/stream.mjpg`, `/status`, `/calibrate` | systemd user unit |
| 8090 | `rtdms-pi --port 8090` | debug HTTP: `/health`, `/status`, etc. | `rtdms-pi-user.service` |
| 8081 | `rtdms-pi` incident server (`incident_port`) | `/incidents*`, `POST /incident` (temporary, to be merged into one server) | `config.py` |

Contract and `app/docs/API.md` say everything is on 8080; code default for the `rtdms-pi` debug port is also 8080 (`config.py`), so three port stories exist. See [[08 API and Integration Specs]] §6.

## 7. Reconciliation with existing docs

| Topic | Source A | Source B | Resolution proposed (assumption — confirm) |
|---|---|---|---|
| SOS channels | `app/docs/ARCHITECTURE.md`: WhatsApp relay + link-free SMS | decision 2026-12-21: no WhatsApp | ARCHITECTURE.md is stale; this HLD supersedes. Update it when `emergency.ts` is migrated |
| Poll rate | ARCHITECTURE/API: poller 5 Hz HTTP | contract v1.2: BLE 1 Hz, HTTP fallback 1 Hz | contract wins; HTTP 5 Hz applies to mock/legacy only |
| SOS countdown | `ux/flow-5-sos.md` and `settings.ts` default: 45 s | decision 2026-12-21: 30 s (manual 10 s) | 30 s wins; code and flow-5 to be changed (issue "Set the SOS countdown to 30 seconds") |
| SOS kinds | app/`relay/types.ts`: crash/manual/unresponsive | relay v1 contract & `relay/src`: crash/manual only | v2 includes all three |
| Report §3.1 architecture | camera/HR sensor MAX30102 wristband, Random Forest fatigue | pivot 2026-11-23: Garmin, HR not a fatigue detector | report text is Project 1 intent; HLD follows the pivot |
| Phone SMS + 123 dial | older ARCHITECTURE: stage-2 call | `emergency.ts` header: "No phone call / 123 dial" | no auto-dial today |

## 8. Quality attributes (pointers)
Unit: <500 ms end-to-end, concurrency budget; link: reconnect without user action; SOS: never display "delivered" without evidence. See [[Subsystems/Open Items and Next Steps]].
