---
title: "Astra review of PRD, HLD and Security — 2026-12-21"
tags:
  - product-docs
  - review
status: open
created: 2026-12-21
---

> Verbatim read-only review by Codex `gpt-6.3-astra` of [[04 PRD - SRS]], [[06 HLD - Architecture]], [[07 LLD - Data Model]] and [[10 Security Privacy and Compliance]]. Findings C1–C4 are app/Pi safety bugs and block release. Fixes to the drafts are pending the owner's decisions.


**Verdict: Do not approve the drafts as a release baseline yet.** The product direction is coherent, but the emergency execution model, delivery semantics, Android lifecycle and consent model have release-blocking gaps.

References below use **PRD**, **HLD**, **LLD** and **SEC** for documents 04, 06, 07 and 10 respectively. This was a read-only source review. Hardware and carrier behaviour remain unverified.

## 1. Critical — safety and factual errors

| Finding | Evidence and required correction |
|---|---|
| **C1. SOS execution depends on a mounted React screen.** | PRD:78–79,95 and HLD:109 imply a dependable countdown. `app/src/app/sos.tsx:45–52,75–90` uses component state and chained JavaScript timers. Process death or suspension can prevent dispatch. Persist the incident UUID, deadline and dispatch state atomically. Move execution into a lifecycle-independent Android component. |
| **C2. Delivery status can falsely indicate success.** | `app/src/services/sos-channels.ts:80–82,163–172` counts opening an SMS composer as success and marks every recipient sent when any submission succeeds. `emergency.ts:140–149` settles after 1.5 seconds using SMS counts alone. This contradicts LLD:178–179. Require recipient-specific submission evidence, correlated callbacks and an explicit `unknown` state. |
| **C3. Watch acknowledgement can suppress unrelated emergencies.** | SEC:47 understates the hazard. `pi/src/rtdms_pi/ble/phone_service.py:63–67,98–103,131–134` handles Garmin writes separately from phone authentication. `garmin_source.py:69–70` accepts ACK state. `app/src/services/watch-ack-cancel.ts:15–29` cancels **every pending incident**. Require authenticated wearable identity, fresh incident-bound acknowledgement and explicit cancellation eligibility. Disable watch cancellation until verified. |
| **C4. Crash timing requirement contradicts detector logic.** | PRD:91,215 promises approximately six seconds. `app/src/crash/detector.ts:50–61,152–160` allows five seconds to stop followed by three seconds of GPS confirmation, plus polling delay. A valid crash can exceed eight seconds. Also reconcile PRD's ≥4 g with HLD:150 and LLD:162's >4 g. Code accepts exactly 4 g (`detector.ts:137`). |

## 2. High — missing release requirements and threats

### Android and Google Play

SEC:88–94 identifies permissions but needs enforceable product behaviour.

- **SEND_SMS:** Google Play explicitly lists physical-safety emergency alerts as an eligible exception. Approval and declaration are still required. Submit early and maintain a build without the permission. [Play SMS policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en)
- **Background location:** Blocking `ACCESS_BACKGROUND_LOCATION` does not automatically satisfy Play. Equivalent foreground-service usage remains reviewable. `app/src/services/runtime.ts:65–69` starts monitoring after onboarding, independently of trip boundaries. Define user-initiated monitoring, termination, disclosure and recovery. [Play location policy](https://support.google.com/googleplay/android-developer/answer/9799150?hl=en)
- **Android 14–16:** Specify `location` and, where applicable, `connectedDevice` foreground-service types, permissions and runtime prerequisites. Test background-start denial, Android 15 boot restrictions and Android 16 job quotas. Do not assume scheduled workers can meet emergency deadlines. [Android FGS requirements](https://developer.android.com/about/versions/14/changes/fgs-types-required) · [Version changes](https://developer.android.com/develop/background-work/services/fgs/changes)
- **Full-screen intent:** SEC:92 oversimplifies eligibility. Automatic grants primarily cover alarms and incoming calls. Check actual access and provide actionable lock-screen notifications when unavailable. Test denied notifications, DND and disabled channels. [Play requirements](https://support.google.com/googleplay/android-developer/answer/13392821?hl=en)
- **Exact alarms and Doze:** Specify operation without exact-alarm access, denied by default for most new installations targeting API 33+ on Android 14+. Test forced idle, process death and OEM battery restrictions. Surface any loss of protection. [Exact alarms](https://developer.android.com/about/versions/14/changes/schedule-exact-alarms) · [Doze](https://developer.android.com/training/monitoring-device-state/doze-standby)

### Cloud, abuse and privacy

1. **Installation authentication.** PRD:169,175 incorrectly marks authenticated installation identity as existing. `relay/src/http/auth.ts:4–30` validates a shared bearer key and UUID syntax independently. Require the per-install secret described in OpenAPI:329–336, revocation, rotation and cross-install isolation tests.
2. **SMS pumping and OTP abuse.** SEC:35 has useful initial controls, but OpenAPI:118–151 exposes unauthenticated OTP operations. Add destination, IP, device and country quotas, resend cooldowns, single-use expiring challenges, attempt limits, enumeration-resistant responses and independent invitation/OTP spend controls. Reserve capacity for genuine emergencies.
3. **Contact consent.** OpenAPI:60–67 offers opt-out invitations while PRD:103 requires affirmative consent. Define SMS-only acceptance without installing Sahi, number reassignment, STOP propagation to queued jobs, revocation and reconfirmation. Prevent location disclosure to unaccepted contacts.
4. **Dispatch correctness.** Require the transactional outbox proposed in Astra Consult:94, authenticated provider callbacks, replay protection, bounded retries and cancellation ordering. Persist one stable emergency ID across restarts. `emergency.ts:119` currently generates a new ID during dispatch.
5. **Location quality.** `emergency.ts:80–92` can return an arbitrarily old fix. Require fix timestamp, accuracy, explicit stale-location wording and a location-unavailable message.

## 3. High/medium — internal inconsistencies

| Topic | Conflict |
|---|---|
| Countdown | PRD:31,79 and SEC:118 say 30 seconds. Build Plan:77 and `app/src/state/settings.ts:68` establish 45 seconds. Manual is 10 seconds (`sos.tsx:46`). HLD:213 misquotes the Build Plan. |
| Automatic trips | PRD:42 marks speed-triggered trips existing. `app/src/services/trips.ts:53–74` starts on online connection and ends after disconnection. |
| Biometrics | SEC:53–54,72 implies transient processing. Heart-rate persistence defaults on (`settings.ts:61`, `services/trips.ts:101–104`, `state/db.ts:97–100`). Correct inventory, consent and deletion requirements. |
| Push privacy | HLD:190 sends name, kind and location through FCM. SEC:38 requires ID-only push. Choose ID-only with authenticated retrieval and define offline presentation. |
| Retention | HLD:195 says ≥24 hours. LLD:152 nightly cleanup can exceed 24 hours, and allows 30-day metadata retention versus SEC:58's 30–90 days. Define maximum deadlines covering queues, logs and backups. |
| States and IDs | PRD:81–82 conflates acknowledgement and delivery. OpenAPI:452–476 separates them. HLD:99 references nonexistent LLD §6.3; correct to §4.3. |

## 4. Five acceptance criteria to replace

The following are proposed release thresholds, subject to pilot validation.

| ID | Replacement |
|---|---|
| **NFR-2** | Across 100 qualifying crash replays, countdown begins within 9 seconds of impact. With connectivity, provider submission and push enqueue each complete within 10 seconds of expiry at p99. |
| **AC-SOS-5** | Kill the process at five countdown offsets. Recovery preserves the original deadline and UUID, produces zero duplicate submissions and never dispatches a cancelled incident. |
| **NFR-3** | On a frozen subject-disjoint dataset, report per-category precision, recall and subgroup sample sizes. Require ≥85% recall and precision per category, with ≤0.2 false alerts per driving hour in pilot testing. |
| **NFR-5** | Complete three two-hour locked-screen drives per supported Android version and test OEM, with zero silent monitoring gaps exceeding 10 seconds and automatic reconnect within 15 seconds of restored availability. |
| **AC-ACC-1** | At creation +24 hours, coordinates are inaccessible through every API and absent from live databases, queues and application logs. Verify using seeded records and an automated expiry audit. |

## 5. OD-1 — choose cloud-provider SMS primary

**Ship cloud-provider SMS plus independent FCM push as the primary Play-distributed path.** It provides centralized consent enforcement, delivery reconciliation, abuse controls and consistent behaviour across SIM configurations.

This requires revising PRD NFR-13 and SEC HAZ-2. Automatic cloud SOS requires connectivity. Display that dependency during setup and driving, retain a durable bounded offline queue, and offer an explicit SMS composer fallback. Never represent composer launch as delivery.

**I would flip to phone-native primary** if Play approves the emergency exception, Egyptian carrier and dual-SIM testing demonstrates materially better emergency reach during data outages, and native execution, consent synchronization and duplicate prevention pass the same release gates.

Until then, retain native SMS as an approved optional fallback and prevent simultaneous uncoordinated sends through both paths.