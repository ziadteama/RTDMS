---
title: "08 API and Integration Specs"
tags: [product-docs, api, integration]
status: draft
owner: unassigned
created: 2026-12-21
sources: [contracts/pi-link/CONTRACT.md, contracts/pi-link/schemas, contracts/pi-link/validate.py, contracts/sos-relay/CONTRACT.md, app/docs/API.md, pi/src/rtdms_pi/config.py, pi/deploy/systemd/rtdms-pi-user.service, relay/src, app/src/services/relay/types.ts, Subsystems/Sahi 1.0 Build Plan.md]
---

**Purpose:** index and summary of every interface in the system, with known mismatches between contract, code and docs.
**Audience:** engineers on either side of a link; test authors.
**How to keep it current:** this is an index — the normative sources stay in `contracts/` (coordinator-owned; change only through a CR). Re-run `python3 contracts/pi-link/validate.py` and update §5 when a mismatch is fixed.

See [[06 HLD - Architecture]], [[07 LLD - Data Model]].

## 1. Interface map

| ID | Interface | Parties | Normative source | Status |
|---|---|---|---|---|
| IF-1 | Pi-link BLE GATT | unit ↔ phone | [contracts/pi-link/CONTRACT.md](../contracts/pi-link/CONTRACT.md) v1.5 | built, partly bench-checked |
| IF-2 | Pi-link HTTP (Wi-Fi AP) | unit ↔ phone | same + [app/docs/API.md](../app/docs/API.md) | built (ports inconsistent) |
| IF-3 | Watch link | unit ↔ Garmin | CONTRACT.md char `0b` + `models/physiology` receiver | PoC |
| IF-4 | SOS relay v1 (WhatsApp) | phone ↔ relay | [contracts/sos-relay/CONTRACT.md](../contracts/sos-relay/CONTRACT.md) | built, **to be removed** |
| IF-5 | Cloud SOS API v2 | phone/contact app ↔ cloud | [[openapi/sos-service-v2.yaml]] | **planned draft** |
| IF-6 | FCM HTTP v1 | cloud ↔ Google | Google docs | planned |
| IF-7 | SMS provider API + callbacks | cloud ↔ provider | provider TBD | planned |
| IF-8 | Phone SMS (`SmsManager`) | phone ↔ carrier | `sahi-native` | built |
| IF-9 | Maps hand-off | phone ↔ Google Maps | link/intent | built (link in SMS currently avoided: link-free GSM-7 text) |

## 2. Pi-link BLE (IF-1), contract v1.5

One GATT service `0000fff0-0000-1000-8000-00805f9b34fb` (shared with the Garmin RR characteristic); phone characteristics `1375193a-7edb-4a34-b3f2-18130239c8a8`-family base `1375193a-7edb-4a34-b3f2-1813023900NN`:

| NN | Name | Props | Schema | Rate |
|---|---|---|---|---|
| 01 | alert | notify, read | `alert` | on change + 1 Hz |
| 02 | status | notify, read | `status` | ≤1 Hz on change, 5 s keep-alive |
| 03 | physio | notify, read | `physio` | ≤1 Hz |
| 04 | settings | read, write | `settings` | — |
| 05 | command | write | `command` | result on 06 |
| 06 | result | notify | `command_result` / `incident_response` | per write |
| 07 | incident | write | `incident_request` | on crash/SOS |
| 08 | clock | write | `clock` | connect + every 60 s |
| 09 | auth | write | `auth` | first write |
| 0a | health | read | `health` | ≤512 B |
| 0b | watch_alert | notify, read | 2 bytes binary `[pattern idx, seq]` | change + 5 s |

Rules: notify payloads ≤240 B; unknown fields ignored, missing required ⇒ dropped (`null`); write-with-response; all writes rejected until `auth`; UTC epoch seconds payload `t` in phone time (`t_src` phone|pi). Schemas: `alert, auth, clock, command, command_result, health, incident_item, incident_request, incident_response, phone_calibration, physio, qr, settings, status` (`contracts/pi-link/schemas/`). Version history: 1 (2026-11-21), 1.1 phone_calibration, 1.2 notify rates, 1.3 one time model + `alert.emergency` + watch_alert, 1.4 `calibration_step`, 1.5 `alert.episode`.

## 3. Pi-link HTTP (IF-2)

| Method | Path | Notes |
|---|---|---|
| GET | `/stream.mjpg` | MJPEG, only while a viewer is connected |
| GET | `/incidents`, `/incidents/<id>/{clip.mp4,data.jsonl,meta.json}` | bearer token; `clip_ready` |
| POST | `/incident` | BLE fallback; `incident_request` → `incident_response` |
| POST | `/calibrate` | empty = Pi-camera run; `phone_calibration` body = ratio |
| GET | `/status /alert /physio /health /settings`, PUT `/settings`, POST `/test_alert`, `/system/*` | debug + HTTP fallback poll |

Auth: `Authorization: Bearer <token>`; the hotspot WPA2 PSK is the outer control.

## 4. Cloud SOS

### 4.1 Current: sos-relay v1 (IF-4) — to be removed
`POST /v1/register`, `POST /v1/sos` (`kind` crash|manual), `GET /v1/sos/{client_id}`, `DELETE /v1/register`, `GET /v1/health`; `Authorization: Bearer <RELAY_API_KEY>` + `X-Install-Id`; limits 5 contacts, 5 SOS/h/install, 60 req/min/key (429). WhatsApp-only statuses. Removed from product per decision 2026-12-21.

### 4.2 Planned: Cloud SOS API v2 (IF-5) — draft
OpenAPI 3.1: [[openapi/sos-service-v2.yaml]] (`status: draft`). Surface:

| Area | Endpoints |
|---|---|
| Install | `POST /v2/installs`, `DELETE /v2/installs/me` |
| Contacts | `PUT /v2/contacts` (replace list), `POST /v2/contacts/invites/{code}/accept` (contact role + OTP), `POST /v2/identity/otp`, `POST /v2/identity/verify` |
| Push | `PUT /v2/device-tokens` |
| Emergency | `POST /v2/emergencies` (crash/manual/unresponsive; idempotent `client_id`), `GET /v2/emergencies/{client_id}`, `POST /v2/emergencies/{client_id}/cancel`, `POST /v2/emergencies/{client_id}/acknowledgements` (contact), `GET /v2/inbox` (contact) |
| Ops | `GET /v2/health` |

Errors use RFC 9457 problem details; `429` with `Retry-After`. Auth schemes: `installAuth` (per-install bearer), `contactAuth` (OTP-verified identity token). Decided 2026-12-21 (to be modelled in v2): phone SMS is the primary path and cloud SMS + push is second, deduplicated per contact; crash countdown 30 s; push payload is alert-only.

## 5. Known mismatches (verified 2026-12-21 against the worktree)

| ID | Mismatch | Evidence | Impact | Proposed fix |
|---|---|---|---|---|
| MM-1 | `physio.json` fixture fails `validate.py`: `ack_age_s` not allowed (`additionalProperties:false`) | `python3 contracts/pi-link/validate.py` → `FAIL physio.json: Additional properties are not allowed ('ack_age_s')`; `safety.py` reads `raw["ack_age_s"]`; fixture has `"ack_age_s": null` | watch ACK path (unresponsive cancel) is outside the contract | CR: add nullable `ack_age_s` to `physio` schema (Phase 1 of build plan) |
| MM-2 | `PiHealth` (app type) lacks `contract`, but `health.schema.json` requires it | `app/src/pi/types.ts` `PiHealth` has no `contract`; schema `required` includes `contract` | "Pi software mismatch" state cannot be shown | add field + parser |
| MM-3 | Port inconsistency 8080 / 8090 / 8081 | contract + API.md: all on 8080; `rtdms-pi-user.service`: stream 8080, runtime `--port 8090`; `config.py` `incident_port=8081`; `check.sh` probes 8090 `/health` | clients cannot know where `/incidents` lives; on the real Pi incidents are on 8081 (temporary) | merge into one server per contract or amend contract |
| MM-4 | Poll rate: `app/docs/API.md` says 5 Hz `/status`, `/alert`; contract v1.2 says BLE 1 Hz (HTTP fallback 1 Hz) | API.md table vs CONTRACT.md §Version history 1.2 | wrong expectations for mock-pi/tests | update API.md (or label as legacy) |
| MM-5 | `unresponsive` SOS kind is not in the relay v1 contract or `relay/src` (`crash`|`manual` only); app type includes it; `incident_request` has no `kind` | `relay/src/domain/validate.ts`; `app/src/services/relay/types.ts` | a relay would reject unresponsive SOS (400) | v2 includes all three; add optional `kind` to `incident_request` (assumption — confirm) |
| MM-6 | Countdown default | `app/docs/ux/flow-5-sos.md` 45 s; `settings.ts` default 45 (choices 30/45/60); decided 30 s; manual SOS 10 s | code and flow-5 disagree with the decision | change to 30 s (issue "Set the SOS countdown to 30 seconds"); OD-2 closed |
| MM-7 | App docs still describe WhatsApp relay | `app/docs/ARCHITECTURE.md` | stale | update on migration |
| MM-8 | Token provisioning: contract says token generated on Pi and shown in QR; dev open mode in use; Astra consult flags a discrepancy with `Open Items and Next Steps.md` | Astra §4 | pairing not truly enforced on the Pi today | resolve before secure pairing phase |
| MM-9 | `FrameRing` jpeg is `None` | `Subsystems/Pi Runtime.md`, build plan | incident clips have no real frames | fix `main.py` |

## 6. Versioning and ownership
Contracts are coordinator-owned; version bump + CR + ACK from both sides. Cloud API v2 versions in the URL path (`/v2`) and in `info.version`; additive fields are not breaking; clients ignore unknown fields (same rule as pi-link).
