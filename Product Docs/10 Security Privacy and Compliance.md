---
title: "10 Security, Privacy and Compliance"
tags: [product-docs, security, privacy, compliance, safety]
status: draft
owner: unassigned
created: 2026-12-21
sources: [CLAUDE.md, Subsystems/Phone-Pi Link.md, Subsystems/Pi Runtime.md, Subsystems/WhatsApp SOS Relay.md, Subsystems/Sahi 1.0 Build Plan.md, Subsystems/Sahi 1.0 Astra Consult 2026-12-21.md, Subsystems/Mobile App End-User Scope.md, app/docs/lifecycle/hard-cases.md, app/docs/EVIDENCE.md, Report/ (ethics section)]
---

# 10 Security, Privacy and Compliance

**Purpose:** threat model, data inventory, ethics commitments, store/legal checklist and safety hazards for Sahi + the in-car unit.
**Audience:** developers, the supervisor, anyone preparing a Play release or a pilot.
**How to keep it current:** add a THR-/HAZ- row when a new interface or data flow appears; tick the checklist when evidence exists. Not legal advice (assumption — have the supervisor or a lawyer confirm).

> [!warning] Policy shift to reconcile
> `app/docs/lifecycle/hard-cases.md` and the app's "no network beyond the Pi" gate describe a **zero-cloud** app (no GMS, no FCM). The 2026-12-21 decision allows a cloud for SOS and push. Trips, biometrics and footage still stay on device. The old text and the privacy copy must be updated before release. FCM also does not work on no-GMS phones (the HUAWEI test phone), so SMS stays the universal path. Decisions 2026-12-21: phone SMS primary, cloud SMS + push second ([[ADR-013 SOS by SMS plus push no WhatsApp]]); push carries the alert only ([[ADR-019 Alert-only push]]); heart rate stored on the phone by default ([[ADR-021 Heart rate stored on the phone by default with disclosure]]); watch cancel disabled ([[ADR-020 Watch cancel disabled until authenticated]]).

## 1. Assets and trust boundaries

Assets: driver video and face landmarks (unit only), heart rate (watch → unit), location (phone), contacts' phone numbers, SOS records (cloud), pairing token, install identity, update packages.
Boundaries: driver ↔ unit (BLE/Wi-Fi), phone ↔ cloud (HTTPS), cloud ↔ SMS provider / FCM, dev machine ↔ everything (Tailscale today).

## 2. Threat model (STRIDE)

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege. Likelihood/impact are team estimates (assumption — confirm).

| ID | Surface | STRIDE | Threat | Today | Planned mitigation | Residual |
|---|---|---|---|---|---|---|
| THR-1 | BLE pairing | S, I, E | **Open mode (`--ble-open`, `RTDMS_BLE_OPEN=1`): any phone in range reads alert/status/HR and sends commands** | Open mode is on in dev; token mode exists (random token, 0600, QR/typed code) | Pairing window (button, 2 min, one owner, per-phone token, revoke); remove open mode from release builds; a startup WARNING already logs it | Physical access to the button; BLE range relay |
| THR-2 | BLE link | I, T | Eavesdrop/replay of notifies | notifies are not encrypted at app layer; token gates writes | Require LE Secure Connections bonding after pairing (assumption — confirm bless/BlueZ support); keep payloads free of video | Passive sniff of status |
| THR-3 | Pi HTTP (`stream.py` :8080, debug HTTP :8090) | I, E | **Live video and `/status` served to any LAN host with no auth** (noted in [[Phone-Pi Link]]) | no auth | Wi-Fi only on the Pi's own hotspot; WPA2 PSK in pairing QR; token on every HTTP request; bind to hotspot interface only; disable debug port in release | Anyone who gets the PSK/token |
| THR-4 | Pairing QR / factory label | I | QR contains Wi-Fi PSK and token; leaked photo = access | per-unit random | Rotate on re-pair; never commit; print on the unit only | Photographed label |
| THR-5 | Phone storage | I, T | Contacts, trips, token, install id on a rooted/lost phone | Keystore-backed secure store for install id; trips/contacts in app storage | Secure store for tokens; contacts encrypted at rest (assumption — confirm); app lock option; "delete all data" (D12) | Rooted device |
| THR-6 | Cloud SOS API | S, T, D | Forged SOS, SMS pumping/spam to arbitrary numbers, cost abuse | relay key **embedded in the APK** (throw-away item in Build Plan) | Anonymous install auth + signature/attestation (Play Integrity, assumption), phone OTP to enrol contacts, SMS only to contacts registered for that install, per-install and per-number rate limits (relay had 5 SOS/h/install, 60 req/min/key), daily cost cap and alarms | Compromised installs within limits |
| THR-7 | Cloud SOS records | R, I | Duplicate sends, lost state, location kept too long | idempotent on `client_id`, 24 h memory TTL in old relay | Postgres, idempotent ids, separate SMS/push jobs, delivery vs acknowledgement states, **coordinates deleted within a 24 h hard maximum, including queues and logs (planned)**, masked logs, encrypted backups off | Provider logs |
| THR-8 | Abuse of contact opt-in | I | Someone enrols a victim's number as contact | opt-in message + `STOP` honoured | OTP confirmation by the contact, `STOP` stored globally, enrolment rate limit | Spam to opted-in number |
| THR-9 | Push tokens (FCM) | I, S | Token theft sends fake SOS pushes to a contact | n/a | Store tokens server-side only, bind to enrolled contact + OTP, rotate on reinstall, **push payload carries the alert only** (emergency id, generic title; ADR-019), app fetches name and location over the authenticated API after sign-in | Notification preview on lock screen |
| THR-10 | Contacts' numbers (PII) | I | Cloud database breach exposes numbers | old relay SQLite on dev machine | Store hashed lookup + encrypted value, minimum retention, delete on unenrol/delete-account, access limited to service role | Breach |
| THR-11 | Location data | I | Track a driver | SOS payload only; none stored on cloud after 24 h, queues and logs included (planned) | Send only during SOS; no continuous upload; coarse option not needed | Contact sees location by design |
| THR-12 | Incident clips | I | Footage of driver leaks | stored on Pi (ring + store), downloaded on demand; app clip path is placeholder (`jpeg=None`) | Pull over hotspot only, never to cloud; auto-expire; user delete; clip contains the driver face — treat as sensitive | Phone gallery copies if user shares |
| THR-13 | OTA update | T, E | Malicious or broken firmware/app update | rsync/tar over ssh by hand | **Signed** packages, version pinning, A/B or last-good rollback, refuse downgrade; store signing key offline | Key loss |
| THR-14 | Supply chain: npm, pip, Docker, GitHub Actions | T | Malicious or abandoned dependency (unofficial Baileys already a risk, being removed) | lockfiles exist for app/relay; pip pins vary | Pin and lock, `npm audit` / `pip-audit` in CI, minimal deps on the Pi, review new deps, SBOM at release | Zero-day |
| THR-15 | Third-party agent skills in `.claude/skills/` | T | Skill with an install script (e.g. `impeccable` downloads a binary on first run) runs on dev machine | listed in `.claude/skills/SOURCES.md` | Review before use, pin commits, do not run on machines holding signing keys or the Pi password | Dev-machine compromise |
| THR-16 | Secrets handling | I | Pi sudo password, relay env, WhatsApp session, `app/.env.local` | outside git in `~/RTDMS-coord/` (0700/0600) | Secret manager in cloud, no secrets in APK, rotate at handover | Single-person knowledge |
| THR-17 | Tailscale / dev access | E | Dev tunnel left as production path | relay and Pi reached via Tailscale | Retire for production; Cloud Run + HTTPS | — |
| THR-18 | Wearable (Garmin, PoC sensor) | S, T | Fake HR packets written to the Pi characteristic | auth gate; Garmin write handled first | Auth required before accepting writes; **watch "I'm OK" cancel disabled until an authenticated wearable identity bound to one incident exists** (ADR-020; astra C3: today any ACK cancels every pending incident); HR is vital-sign display only, not an alert source on its own | Medium until ADR-020 is built |

## 3. Data inventory

| Data | Where | Retention | Who can see | Leaves device? |
|---|---|---|---|---|
| Camera video, face landmarks, gaze | Unit RAM only | frames discarded; no persistent camera biometric storage (Report); heart rate is the exception, on the phone, see below | nobody | no |
| Heart rate / RR from watch | Unit RAM; **phone SQLite `hr` table, stored by default** (`saveTripHeartRate` on; `settings.ts:61`, `services/trips.ts:101–104`, `state/db.ts:97–100`) | Pi: not written to disk (receiver built with `log=None`). Phone: kept with the trip until the driver deletes it; disclosure at consent and Settings → Privacy, with a delete control (ADR-021) | driver | no |
| Incident clips (25 s) | Unit store; copy on phone if downloaded | until driver deletes / expiry (assumption — confirm) | driver | no (never to cloud) |
| Trips, scores, events | Phone | until driver deletes | driver | no |
| Driver name, contacts (name, number) | Phone; copy in cloud for SOS | cloud: until unenrol/delete | driver; service operators (restricted) | **yes** (cloud) |
| SOS record: id, kind, time, status (no coordinates) | Cloud | **30 days** (assumption — confirm; replaces the earlier 30–90 days) | operators | yes |
| SOS coordinates | Cloud, and any queue, log or backup that copies them | **hard maximum 24 h from creation (assumption — confirm)**; not left to a nightly job that can run late; verified by an automated expiry audit (AC-ACC-1) | contacts after sign-in; operators | yes |
| Push tokens | Cloud | until unenrol/uninstall | operators | yes |
| Install id | Phone secure store; cloud | until reset | operators | yes |
| Pairing token | Pi file (0600); phone secure store | until unpair | — | no |

**Deletion / export:** "Delete all data" (D12) wipes the phone; add a cloud delete request keyed by install id (deletes contacts, tokens, SOS records) and a JSON export of trips and contacts (assumption — confirm). Show both in Settings → Privacy and my data.

**Consent:** (1) driver consent screen at first run, plain words, covers camera monitoring, location for SOS, SMS, what goes to the cloud, and that heart rate is stored on the phone by default with a way to turn it off and delete it; (2) contacts consent through opt-in message/OTP, `STOP` honoured; (3) ability to disable monitoring; (4) pilot participants sign a separate consent for any recorded data.

## 4. Ethics commitments (Report §1.3 and ethics section, CLAUDE.md)

| Commitment | How it is kept | Evidence needed |
|---|---|---|
| Local/edge processing; biometrics stay on the unit/phone | models run on the unit; heart rate is stored on the phone by default with disclosure and delete (ADR-021, an exception to the Project 1 wording); only SOS data goes to cloud | code grep + data-flow review |
| Consent and transparency | consent screen, plain-words "what we see" page | UX flow |
| Ability to disable monitoring | setting on phone and unit | D-check (assumption — add) |
| Fairness across age, gender, skin tone | per-group accuracy report from pilot and public sets (UTA-RLDD, MRL, DG-Unicamp) | TC-HW-9 |
| Avoid alert fatigue / false alarms | severity-graded patterns, quality gates, fusion cross-checks, false alerts/h in pilot | TC-HW + pilot |
| Driver retains responsibility | driver-assistance wording in app, store listing and manual; no "prevents accidents" claims | copy review |
| Continuous post-deployment validation | field logs of alert counts (local), pilot feedback | handover task |

## 5. Compliance checklist

**Data protection reference:** Egypt Personal Data Protection Law No. 151 of 2020 (reference only — confirm the executive regulations and any licence/registration duty with a lawyer; assumption). The owner stated that regulation of *automated emergency messages* is not a constraint; basic data-protection duties still apply: lawful basis (consent), purpose limitation, minimisation, security, retention limits, data-subject rights (access, deletion), breach handling, and care with cross-border processing if the cloud region is outside Egypt.

| # | Item | Gates what | Status |
|---|---|---|---|
| C1 | Privacy policy URL, matching the data inventory | Play listing | todo |
| C2 | Play Data Safety form: location, contacts/phone numbers, device IDs, push tokens, SMS | Play listing | todo |
| C3 | **SMS permission (`SEND_SMS`)**: Play restricts SMS/Call Log permissions to default-handler or approved exceptions and requires a Permissions Declaration; check whether "emergency SMS" qualifies. Phone-native SMS is the primary path (decided 2026-12-21); the driver pilot ships as an APK, so apply for the emergency-alert exception before the Play release ([[ADR-017 APK pilot then Google Play]]). If not approved, the Play build falls back to cloud-primary SMS plus a composer fallback | **gates publishing** | open (verify current Play policy) |
| C4 | `CALL_PHONE` use for the emergency call | Play review | todo |
| C5 | Foreground service types (location) declared with in-app justification; `FOREGROUND_SERVICE_LOCATION` | **gates publishing** | todo |
| C6 | Background location: app currently blocks `ACCESS_BACKGROUND_LOCATION`; if the foreground service is enough, keep it that way; otherwise Play prominent-disclosure and video are required | **gates publishing** | verify |
| C7 | `USE_FULL_SCREEN_INTENT` (SOS countdown): Android 14+ restricts to calling/alarm apps; declare use | **gates publishing** | verify |
| C8 | Battery optimisation exemption prompts (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`) restricted on Play | Play review | verify |
| C9 | Prominent in-app disclosure before location and SMS permissions | Play | todo |
| C10 | Account/data deletion path in app and on web | Play (since 2024 for apps with accounts) | todo |
| C11 | Target API level current, 64-bit, signing via Play App Signing | Play | todo |
| C12 | Wireless: Bluetooth and Wi-Fi regulatory approval of the unit (NCA Egypt / CE/FCC) if sold; Pi 5 module is pre-certified, final enclosure still needs a check | commercial sale only | out of scope for the graduation prototype (assumption — confirm) |
| C13 | Driver-monitoring camera in vehicle: employer/fleet consent rules apply to B2B use | commercial | later |
| C14 | Open-source licence audit of dependencies (MediaPipe, YOLO26/Ultralytics AGPL, Hailo toolchain) | distribution of the unit | todo (Ultralytics licence is a known concern — assumption, verify) |

## 6. Safety hazards

| ID | Hazard | Cause | Mitigation | Verification |
|---|---|---|---|---|
| HAZ-1 | **False SOS** (message and call sent when no crash) | bump, dropped phone, roller coaster | 4 g + speed drop + stillness + armed only above 20 km/h; visible countdown with cancel; retraction message; replay before auto-escalation | TC-SOS-2, TC-SOS-7, M1–M3 |
| HAZ-2 | **Missed SOS** | crash with low g, phone destroyed or out of coverage, app killed, no GPS | phone SMS (primary) needs no data; cloud SMS + push is second and needs data, with a bounded offline queue; show that dependency in setup; heartbeat + unit-side "driver not responding" trigger; permission/battery banners; document the limit (M4 loose phone) | TC-LIFE-1, D9, TC-SOS-3 |
| HAZ-3 | **Alert distracts or startles the driver** | loud buzzer, screen use while driving | voice and buzzer patterns graded; driving lock above 10 km/h (D4); no decoration while moving; never auto-popup text input | D4, cabin test TC-HW-10 |
| HAZ-4 | **Alert fatigue** leads driver to disable the system | too many false alerts | tune thresholds with pilot data; quality gates; cross-modal confirmation | pilot false alerts/h |
| HAZ-5 | Over-reliance | driver believes system will catch drowsiness | wording: assistance only; "take a break" coaching | copy review |
| HAZ-6 | Unit fault silently disables monitoring | camera/model failure shows "Normal" | bad input → null / UNAVAILABLE, never a guess; app shows "unit not ready"; buzzer self-test at start | D7, TC-PI |
| HAZ-7 | Pi/phone mount or cable hazard in the cabin | mounting | mount guidance, no cables across airbag zones (assumption — confirm) | install guide |
| HAZ-8 | SOS to wrong person | wrong/typo number | OTP-confirmed contacts, test message button | TC-SOS-1 |
| HAZ-9 | Privacy harm to contacts/driver | breach | §2 mitigations, retention limits | audit |

## 7. Open items

- Closed 2026-12-21: phone SMS primary (OD-1), 30 s crash countdown (OD-2, code still 45 s until the issue lands). C3 (Play `SEND_SMS`) is now a release gate for the Play build, not a path decision.
- Retention: coordinates 24 h hard maximum and coordinate-free metadata 30 days are assumptions to confirm; clip expiry and export format still open.
- Astra C1–C4 safety defects ([[04 PRD - SRS]] §4) and the Android lifecycle items in [[Astra review 2026-12-21]] §2 remain open.
- Owner of the privacy policy and breach contact after graduation ([[11 Deployment and Handover]]).
