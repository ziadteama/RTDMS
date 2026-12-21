---
title: "11 Deployment and Handover"
tags: [product-docs, deployment, operations, handover]
status: draft
owner: unassigned
created: 2026-12-21
sources: [Subsystems/Dev Environment and Test Devices.md, Subsystems/Pi Runtime.md, Subsystems/WhatsApp SOS Relay.md, Subsystems/Sahi 1.0 Build Plan.md, pi/deploy/deploy.sh, pi/deploy/install.sh, pi/deploy/check.sh, relay/deploy/, app/eas.json, CLAUDE.md]
---

# 11 Deployment and Handover

**Purpose:** how each part is built, deployed, rolled back and watched today, what to add, and what must be handed over after graduation.
**Audience:** the next maintainer, the supervisor, whoever stands up the cloud service.
**How to keep it current:** update when a script, host or secret location changes; the runbooks linked here are the detail, this is the map.

## 1. Environments

| Env | What | Status |
|---|---|---|
| Dev laptop (Linux, Node 24, Docker) | Metro, gates, `relay` service, `adb`, Tailscale node | in use |
| Pi unit (Pi 5 8 GB, Debian 13) | `rtdms-pi-user` service, models, camera server `stream.py` :8080, debug HTTP :8090, BLE | BLE part runs on the Pi; camera, buzzer, hotspot parts never run on the Pi (CLAUDE.md) |
| Phone dev build | Sahi dev client (`@teamaziad/sahi`, package `edu.aast.rtdms.sahi`) on realme GT 6T; HUAWEI Android 10 as no-GMS check | in use |
| Phone release build | signed APK/AAB | not built (Phase 5) |
| Cloud staging / prod | Cloud Run + Postgres + queue + FCM | planned (Phase 3) |

Reach the Pi through Tailscale (never for latency numbers) or a direct cable; addresses and habits in [[Dev Environment and Test Devices]].

## 2. How each part is built and deployed today

| Part | Build | Deploy | Config / secrets |
|---|---|---|---|
| `pi/` runtime | Docker verify image (pytest, ruff, mypy) | `RTDMS_PI_HOST=user@host pi/deploy/deploy.sh [--ref REF] [--install [--open\|--secure]]` sends only changed committed files over ssh, backs them up to `~/rtdms-pi/.bak-<stamp>/code.tgz` (last 5), restarts, and ends with `check.sh --wait 120`. Older flow: tar-over-ssh of `pi/src` and `systemctl --user restart rtdms-pi-user` | Pi user service `rtdms-pi-user` (`--no-camera --ble --buzzer none --port 8090`, `Nice=10`, `CPUWeight=20`); state in `~/.local/state/rtdms` (token mode 0600); open BLE mode only via `--open` drop-in; Pi sudo password in `~/RTDMS-coord/secrets/pi.env` (0600) |
| Models on Pi | `models/distraction` NCNN FP32/INT8/ONNX release models committed in git; action_v2 INT8 models in `models/distraction/models/action_v2/`; face via MediaPipe; run through `scripts/stream.py --hybrid` | shipped with the same checkout under `~/rtdms-pi/` (venv with `--system-site-packages`; `pip install -e './pi[ble]'`) | Hailo toolchain/HAT+ setup in [[Pi Setup Plan]] and [[Raspberry Pi 5 Target]]. Concurrent bench on Pi pending |
| Hotspot | `pi/deploy/hotspot/` nmcli scripts | `install.sh` | Wi-Fi PSK appears only in the pairing QR; never commit |
| Relay (today) | `relay/` Node, `npm ci` | user service `rtdms-relay` via `relay/deploy/install-service.sh`, `Restart=always`, runs from the checkout in `~/RTDMS/relay` (a branch switch changes the running code at next restart); reached over Tailscale; HTTPS not set up | `~/RTDMS-coord/relay-data/relay.env` (RELAY_API_KEY, PORT=8088, DB path, auth dir); WhatsApp session in `relay-data/auth` (the account; keep private). **Being replaced** — WhatsApp/Baileys is dropped |
| Cloud SOS (planned) | container image from rebuilt `relay/` | Cloud Run + Postgres, queue for sends, direct FCM, SMS provider (open decision) | secrets in Secret Manager; region choice (assumption — confirm, see PDPL note in [[10 Security Privacy and Compliance]]) |
| Android app | `cd app && npm ci`; cloud build `npx eas-cli build --profile development --platform android --non-interactive` (profiles `development`, `preview` in `eas.json`); local: `expo prebuild -p android && ./gradlew assembleDebug` | `adb -s <serial> install -r sahi-dev.apk`; JS served by Metro (`npx expo start --dev-client --port 8081`, `adb reverse`); rebuild only when native code or permissions change | gitignored `app/.env.local`; **no release keystore or Play account yet** (assumption — confirm) |
| Contracts | `contracts/pi-link`, `contracts/sos-relay` | changed only by CR on the coordination board | `validate.py` currently fails (see [[09 Test Plan and QA Strategy]]) |

## 3. Config and secrets rules

- Nothing secret in git. Today's locations: `~/RTDMS-coord/relay-data/`, `~/RTDMS-coord/secrets/pi.env`, `app/.env.local`, Pi token file. All are on one person's laptop: back them up in a team password manager at handover.
- The relay API key must not ship inside the release APK (Build Plan lists it under "throw away"); use anonymous install auth.
- Pairing QR strings and WhatsApp QR files hold secrets; delete after use.
- Release unit runs token/pairing mode, never `--open`.
- Rotate on handover: Pi password, relay key, Tailscale auth, Expo/EAS and Google accounts.

## 4. Rollback per component

| Component | Rollback |
|---|---|
| Pi code | `RTDMS_PI_HOST=... pi/deploy/deploy.sh --rollback` (newest `.bak-*`), then `check.sh`; or deploy an earlier `--ref`. Uninstall units: `install.sh --uninstall` |
| Pi OTA (planned) | A/B or last-good slot, signed packages, auto-rollback if `check.sh`/health fails after boot (TC-OTA-1) |
| Models | models are files in git: redeploy the previous commit; keep NCNN FP32 default as fallback over INT8 |
| Relay (today) | `git checkout` previous commit in `~/RTDMS/relay`, `systemctl --user restart rtdms-relay`; re-link WhatsApp via `relay/deploy/relink-whatsapp.sh start` if logged out (401) |
| Cloud (planned) | Cloud Run revision traffic switch to previous revision; DB migrations must be backward compatible for one release (assumption) |
| Android app | install previous APK (`adb install -r`; same signing key); Play: staged rollout + halt; keep the last two builds; contract versions must stay compatible (`PiHealth.contract`) |
| Contracts | revert the CR; Pi and app must support N and N-1 during rollout |

## 5. CI/CD — none exists; what to add

No `.github/workflows` today. Minimum useful set (assumption — confirm with owner):

1. PR job per zone with path filters: `app` (tsc, eslint, jest, expo-doctor), `pi` (docker verify), `models/*` (docker verify), `fusion` (pytest), `relay`/cloud (tsc, eslint, vitest), `contracts` (validate.py).
2. Dependency audit (`npm audit`, `pip-audit`) and secret scan on every PR.
3. Android build job producing a debug APK artifact on `main`; release signing only on a protected tag.
4. Branch protection on `main` (trunk-based, zone prefixes per `.cursor/rules/git-branching.mdc`).
5. Cloud: build image, deploy to staging on merge, prod on manual approval.
6. Hardware tests (TC-HW, D, M) stay manual; log results in EVIDENCE.

## 6. Monitoring and health

| Component | Today | Planned |
|---|---|---|
| Pi | `GET /health` on the debug HTTP and the BLE `health` characteristic (CPU, throttle bits, models capability map, `contract`); `pi/deploy/check.sh` green/red readiness (`--boot` writes a ready file and a journal line); `rtdms-ready.service`; journald config in `pi/deploy/system/` | surface health in the app (non-technical), `vcgencmd get_throttled` logged, thermal alerts for 50 °C cabin |
| Relay | `curl localhost:8088/v1/health` (`whatsapp: connected`), `journalctl --user -u rtdms-relay` | — |
| Cloud | none | uptime check, error-rate and queue-depth alerts, SMS provider failure and **cost** alarms, delivery-rate dashboard, logs with masked numbers and no coordinates |
| App | Diagnostics screen (hidden), heartbeat logs in drive tests | crash reporting without personal data (assumption — confirm it is allowed by the privacy policy) |

## 7. Runbooks (link, do not copy)

- [[Dev Environment and Test Devices]] — devices, Metro, adb habits, gates, gotchas (AppArmor `bwrap`, `/tmp` size).
- [[Pi Runtime]] and `pi/README.md` — service, BLE, incidents, debug endpoints.
- [[Pi Setup Plan]], [[Raspberry Pi 5 Target]], `pi/deploy/hotspot/README.md`.
- [[WhatsApp SOS Relay]] and `relay/README.md` — current relay ops, to be replaced by a cloud runbook (to write in Phase 3).
- [[Orchestration Playbook]], [[Agent Guide]] — how agents and verification work.
- [[Open Items and Next Steps]], [[Project Log 2026-12]] — current state.

## 8. Ownership and handover checklist

After graduation (June 2026 report date; owner to confirm timeline), the repo needs a named maintainer per zone. `owner: unassigned` appears in all Product Docs until then.

- [ ] Name owners: app, Pi/runtime, models, cloud, contracts, docs; a second person for each.
- [ ] Move all secrets from `~/RTDMS-coord/` and `app/.env.local` to a shared manager; rotate them.
- [ ] Transfer accounts: GitHub org/repo, Expo/EAS (`@teamaziad`), Google Play developer account (to be created), Google Cloud project and billing, SMS provider, Tailscale tailnet, Firebase project, domain/DNS.
- [ ] Hand over physical kit: Pi 5 + AI HAT+, IR camera, buzzer/vibration motor, Garmin FR265, cables, SD card images; label each.
- [ ] Publish a golden SD image and a `deploy.sh` walkthrough that a new person can follow without the author.
- [ ] Datasets, trained artifacts and licences (UTA-RLDD, AUC, MRL, DG-Unicamp, WESAD) and where the copies are stored.
- [ ] Release signing keys and OTA signing key: offline backup in two places.
- [ ] Cloud: runbook, budget alarm, on-call contact, data-deletion procedure ([[10 Security Privacy and Compliance]]).
- [ ] CI added (§5) and green on `main`.
- [ ] Evidence: EVIDENCE.md refreshed on the final build; hardware numbers promoted from Docker to Pi.
- [ ] Privacy policy contact and breach procedure owner.
- [ ] Decommission: remove the WhatsApp session/number, Tailscale relay path, and `--ble-open` from every unit.
