# Sahi App Lifecycle Design Document

## 1. Overview and Target Environment

Sahi is an Android driver-monitoring companion application for a Raspberry Pi 5 unit mounted in a vehicle. The application is built with Expo SDK 58 (React Native 0.88, Hermes, New Architecture, TypeScript strict) and includes a local Kotlin native module (`modules/sahi-native`).

### 1.1 Target Device Constraints

#### 1.1.1 Current Hardware Reference: realme GT 6T (RMX3853)
The CURRENT primary test phone is a realme GT 6T (model `RMX3853`):
- Operating System: Android 16 (SDK 36) with ColorOS.
- Chipset: Qualcomm Snapdragon 7+ Gen 3.
- Services: Google Play services present. However, Sahi strictly maintains a zero-cloud boundary and **never assumes GMS in code** (no Play Services APIs, no Firebase Cloud Messaging / FCM).
- Android 12+ Permission Architecture:
  - Bluetooth: Runtime `BLUETOOTH_SCAN` and `BLUETOOTH_CONNECT` permissions (Android 12+ / SDK 31+).
  - Notifications: Runtime `POST_NOTIFICATIONS` permission (Android 13+ / SDK 33+).
  - Foreground Service Location Constraint: Foreground-service type location (`FOREGROUND_SERVICE_LOCATION`, Android 14+ / SDK 34+) strictly requires while-in-use location (`ACCESS_FINE_LOCATION` or `ACCESS_COARSE_LOCATION`) to be granted *prior* to launching the foreground service (Android 16 enforcement: unverified, test on device).
- Power Management & Background Reclamation (ColorOS):
  - Aggressive proprietary OEM process reclamation (ColorOS battery optimization, "Allow background activity", and "Auto-launch" controls). ColorOS restricts background tasks, background Bluetooth scanning, and foreground service execution unless explicitly configured by the user (Android 16 behavior: unverified, test on device).

#### 1.1.2 Reference / Returning Target: Huawei Y9a (FRL-L22) & Generic No-GMS
The secondary/returning reference test target is a Huawei Y9a (model `FRL-L22`):
- Operating System: Android 10 with EMUI 10.1.
- Chipset: MediaTek Helio G80.
- Services: No Google Mobile Services (GMS), no Google Play Services, HMS only, no Firebase Cloud Messaging (FCM).
- Power Management: Aggressive proprietary OEM process reclamation (EMUI PowerGenie). EMUI terminates background tasks, ignores standard Android foreground service conventions if deemed power-intensive, and blocks standard system broadcast intents (including `BOOT_COMPLETED`) unless manually configured by the user.
- Generic No-GMS Column: Pure AOSP and de-Googled devices operate under standard Linux Low Memory Killer (LMK) and platform Doze without push fallbacks. Because the Huawei device may return and Sahi targets generic de-Googled environments, code must never assume GMS.

### 1.2 Core Architectural Principles
1. Audience & Scope: The audience is the driver of a personal car (`.cursor/rules/end-user-product.mdc`). Three tabs: **Drive**, **Trips**, **Settings**. Engineering items (hardware metrics, numeric thresholds, detector toggles, manual address entry, demo mode) live in a hidden Diagnostics screen (tap version 7 times in Settings > About).
2. Local-Only Boundary: Zero cloud dependencies, zero external analytics, zero remote push services. All telemetry, contacts, and tokens remain strictly between the phone and your Sahi unit. Never assume Google Mobile Services (GMS) in code, even when running on devices with Google Play services present.
3. English-Only Application: The application interface, consent statement, system notifications, and documentation are strictly English only. Alerts and the SOS countdown are spoken in recorded Egyptian Arabic, with the phone's English voice as the fallback (ADR-023).
4. Hybrid Link Split (`contracts/pi-link/CONTRACT.md`, `Subsystems/Phone-Pi Link.md`):
   - Bluetooth Low Energy (BLE): Always-on control, safety, and telemetry plane. Unit acts as GATT peripheral; phone acts as central. Carries alerts, status, physiology, clock synchronization, settings, and crash incident trigger writes.
   - Wi-Fi Hotspot: High-bandwidth bulk data plane only. Connects solely for setup/calibration video alignment and recorded incident clip downloads (`/incidents/*`). Live camera video is never streamed on the Drive tab while driving. The network is unbound immediately when not in active use.
5. Separation of Safety Detection from Connectivity: Crash detection and emergency escalation execute entirely on the phone using device sensors (IMU at 100 Hz, GPS speed). They do not depend on the unit link being online.
6. Strict Parsing Policy (`app/src/pi/parse.ts`): Malformed payloads, missing required fields, or unsupported contract versions yield `null`. The application never guesses, interpolates, or displays synthesized defaults.

---

## 2. Top-Level State Machine

### 2.1 State Diagram (`stateDiagram-v2`)

```mermaid
stateDiagram-v2
    [*] --> Install

    state "Onboarding Flow" as Onboarding {
        Install --> Consent: App Launch (unconsented)
        Consent --> Permissions: Agree to Terms
        Permissions --> Pairing: Audit Complete
        Pairing --> Calibration: BLE Bonded + Token Written
        Pairing --> Idle: Skip Calibration
        Calibration --> Idle: Calibrated / Cancelled
    }

    state "Operational Loop" as Operational {
        Idle --> TripAutoStart: BLE Connected + Speed > 10 km/h
        TripAutoStart --> Driving: Speed > 10 km/h (Trip Active)
        Driving --> Driving: Speed > 10 km/h (Driving Lock Engaged)
        Driving --> Idle: Speed < 7 km/h (Stationary, BLE Active)
        Driving --> Backgrounded: Screen Off / User Switches App
        Backgrounded --> Driving: App Foregrounded
        Driving --> TripEnd: BLE Offline > 60 s / Manual Pause
        Backgrounded --> TripEnd: BLE Offline > 60 s
        TripEnd --> Idle: Summary Saved
    }

    state "Edge & Failure States" as EdgeCases {
        Driving --> KilledByOem: ColorOS / PowerGenie SIGKILL
        Backgrounded --> KilledByOem: ColorOS / PowerGenie SIGKILL
        Idle --> KilledByOem: System Memory Reclamation
        KilledByOem --> Idle: Relaunch (Gap Detected)
        KilledByOem --> DeviceReboot: Hardware Reboot
        DeviceReboot --> Idle: Boot Completed / User Launch
        Operational --> ContractMismatch: health.contract != App Version
        ContractMismatch --> Operational: Degraded Mode
        Operational --> AppUpdate: Package Replaced
        AppUpdate --> Operational: Migration / Audit Done
    }

    state "Teardown & Erasure" as Teardown {
        Operational --> Unpair: User Removes Pi
        Unpair --> Pairing: Re-pair Requested
        Unpair --> Idle: Standalone Mode
        Operational --> DataDeletion: Delete All Data
        DataDeletion --> Consent: Storage Wiped / Reload
        Operational --> Uninstall: OS Removal
        Uninstall --> [*]
    }
```

### 2.2 Global State Transition Table

| Current State | Trigger / Event | Target State | Actions & Side Effects |
|---|---|---|---|
| `install` | Process startup; `onboarded === false`, `consentedAt === null` | `consent` | Verify SQLite tables; route to `/(onboarding)/consent` (`app/src/app/index.tsx`). |
| `consent` | User taps "Agree" | `permissions` | Write `consentedAt = Date.now()` to KV-store; route to `/(onboarding)/permissions`. |
| `permissions` | User completes review / requests permissions | `pairing` | Audit system permissions (Android 12+ BLE, notifications, while-in-use location, phone/SMS); route to `/(onboarding)/connect` or `/pair`. |
| `pairing` | QR scanned, BLE bonded, auth token written to char `0x09` | `calibration` or `idle` | Save Wi-Fi PSK and BLE token to SecureStore; sync clock; route to `/calibrate` or tabs. |
| `calibration` | Calibration finishes or user exits | `idle` | Send `POST /calibrate`; unbind Wi-Fi; route to Drive tab. |
| `idle` | BLE connected AND GPS speed > 10 km/h | `trip auto-start` | Acquire wake lock; create trip row in SQLite; start location foreground service (requires prior while-in-use location grant; Android 16 behavior: unverified, test on device). |
| `trip auto-start` | Trip record created in SQLite | `driving` | Subscribe to BLE notifies; start 100 Hz IMU; arm crash monitor if speed > 20 km/h. |
| `driving` | Speed > 10 km/h | `driving` (locked) | Hide tabs and metrics; display full-screen state and hold-to-SOS (`useDrivingLock.ts`). |
| `driving` | Speed < 7 km/h | `driving` (unlocked) | Restore metrics and tabs; driving lock disengaged. |
| `driving` | Home pressed / screen locked | `backgrounded` | Keep foreground service, 100 Hz IMU, and BLE active; post ongoing notification. |
| `backgrounded` | User returns app to foreground | `driving` | Restore screen rendering; re-evaluate driving lock. |
| `driving` / `backgrounded` | BLE disconnected > 60 s OR manual pause | `trip end` | Close open trip in SQLite; calculate safety score; stop foreground service and IMU. |
| `trip end` | Cleanup complete | `idle` | Set `tripId = null`; release wake lock; display trip card. |
| `driving` / `backgrounded` | OS OEM battery manager terminates process (`SIGKILL` via ColorOS / PowerGenie) | `killed by OEM` | Hardware drops link; heartbeat ceases; process dies silently without `onDestroy()`. (Android 16 kill behavior: unverified, test on device). |
| `killed by OEM` | User launches app from launcher | `idle` | Detect heartbeat gap; show pause banner; close stale trip in SQLite. |
| `Any` | Device powers off or restarts | `device reboot` | OS halts. The native SOS receiver can recover at `LOCKED_BOOT_COMPLETED`. Normal startup uses `BOOT_COMPLETED` (if permitted by ColorOS / EMUI auto-launch controls; Android 16 delivery: unverified, test on device). |
| `device reboot` | `BOOT_COMPLETED` received or app launched | `idle` | Close stale trip; inspect heartbeat gap; re-arm monitoring if enabled. (Android 16 startup: unverified, test on device). |
| Any active | Package update installed (`MY_PACKAGE_REPLACED`) | `app update` | Run SQLite schema migrations; re-audit permissions (Android 12+ BLE, notification, while-in-use location) and battery exemptions. |
| `idle` / `driving` | `health.contract != app version` | `contract mismatch` | Display "Pi software mismatch" banner; keep compatible characteristics; drop invalid ones. |
| Any operational | User selects "Forget this unit" in Settings -> Your Sahi unit | `unpair` | Require a fresh Forget result and an unowned unit before clearing the BLE token and Wi-Fi credentials. |
| Any operational | User selects "Delete all data" in Settings -> Privacy and my data | `uninstall & deletion` | Check and clear the native SOS journal only when idle, then wipe phone data and request cloud deletion. Unit ownership is managed through Forget this unit. |
| Any | User uninstalls application via Android OS | `uninstall & deletion` | OS deletes application sandbox; Pi token remains until rotated on Pi. |

---

## 3. BLE link rules (app side, v1.2)

- Transport choice: while the BLE link is `online` the app sends no HTTP polls; alert, status and physio notifications update the live store directly. More than 3 s without any notify marks the unit offline.
- Fallback: if BLE is configured but not online, `/status` and `/alert` are polled over HTTP at 1 Hz. If no BLE name is stored (dev or mock Pi), the old 5 Hz HTTP poll applies. When BLE returns, HTTP polling stops at the first notify. Video, clips and frames always use HTTP.
- Link states: `idle` (no target, demo, or stopped: no timers, no scan), `scanning`, `connecting`, `online`, `offline` (reconnect with 1 s to 15 s backoff, jittered; a rejected token keeps retrying at the longest delay so a re-pair can recover).
- On connect: request MTU 247, write `auth` (token) first, then `clock`, then subscribe to 01, 02, 03 and 06.
- Pairing fields: QR `B` (BLE name, up to 29 chars), `K` (token, 16+ chars), `V` (contract version). Name goes to settings (`bleName`, `bleDeviceId` once known); the token only to secure storage. A BLE-only QR (no Wi-Fi) is valid. Manual entry exists for development.
- Pairing without a code (DEV open mode): the pair screen's "Find my Sahi unit" scans for `RTDMS-Pi`, lists units with signal, and a tap saves `bleName` and `bleDeviceId` with NO token; the link then skips the `auth` write. If the unit is in token mode the clock write is rejected (ATT 0x08), the link reports `lastError = 'auth'`, the previous pairing is put back and the screen shows "This unit needs a pairing code" with the code entry open. The Diagnostics link row reads "Open link (no code)" when connected without a token. Open mode is insecure and dev only; a real pairing mode (Pi accepts the first phone for 2 minutes after a button press, app stores a server-issued token) comes later, see `Subsystems/Phone-Pi Link.md`.
- Permissions: `BLUETOOTH_SCAN` and `BLUETOOTH_CONNECT` (Android 12+) or location (Android 11 and below), requested in onboarding and before the first link start.
- Retries: only reads, `PUT /settings` and incident writes with a `client_id` fall back to HTTP automatically; calibrate, test alert and system commands are never replayed.
- Not verified on a device yet: background behaviour with the screen off (ColorOS), MTU actually granted, reconnect after the Pi restarts.

## Contents

- [Lifecycle states 1-8: install to driving](lifecycle/states-setup.md)
- [Lifecycle states 9-16: trip end to data deletion](lifecycle/states-running.md)
- [Lifecycle hard cases](lifecycle/hard-cases.md)
- [Lifecycle open questions](lifecycle/open-questions.md)
