---
title: "ADR-013 SOS by SMS to every contact plus push, no WhatsApp"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: "[[ADR-012 WhatsApp SOS via Baileys]]"
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Sahi 1.0 Astra Consult 2026-12-21]]; [[Astra review 2026-12-21]]"
---

# ADR-013 SOS by SMS to every contact plus push, no WhatsApp

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21 (amended the same day with the owner's decisions on the SMS path and the countdown; closes OD-1 and OD-2)

## Context
The Baileys relay carries ban risk and the user is building a polished full product app (Sahi 1.0). Two questions stayed open: which SMS path is primary, and how long the SOS countdown is.

## Decision
No WhatsApp. SOS = SMS to every contact plus a push to contacts who have Sahi.
- **Primary path: the phone's own SMS** (works without mobile data; already built).
- **Second path: cloud-provider SMS + FCM push** via Sahi's cloud, as fallback and extra coverage. `relay/` is reused as the cloud service ([[ADR-018 Cloud Run plus Postgres reusing relay]]).
- **No simultaneous uncoordinated sends:** dedupe per contact so one contact does not get the same emergency twice from two paths. The coordination rule (for example, the cloud sends only if the phone has no sent report within a bounded time) is to be specified in `sos-relay` v2 (assumption — confirm).
- **Crash countdown 30 s** (the code default is 45 s in `app/src/state/settings.ts:68`; the issue "Set the SOS countdown to 30 seconds" changes it). The manual SOS countdown stays 10 s.
Egyptian rules on automated emergency messages are not a planning constraint (user, 2026-12-21).

## Alternatives considered
- **Cloud-provider SMS primary (astra's recommendation, rejected).** Astra argued for central consent enforcement, delivery reconciliation, abuse controls and consistent SIM behaviour. It needs mobile data for every automatic SOS. Astra would flip to phone-native if: Play approves the `SEND_SMS` emergency exception; Egyptian carrier and dual-SIM tests show better reach during data outages; and native execution, consent sync and duplicate prevention pass the same release gates. The owner chose phone-native first; those conditions become release gates ([[10 Security Privacy and Compliance]] C3).
- Keep WhatsApp: rejected.
- SMS only, no push: loses acknowledgement for app users.
- 45 s countdown: rejected; 30 s is faster for a real crash, and cancel stays easy.

## Consequences
- Never show a composer launch as delivery; delivery states need provider or carrier evidence ([[04 PRD - SRS]] FR-SOS-4/5).
- If Play does not approve `SEND_SMS`, the Play build falls back to cloud-primary and a composer fallback ([[ADR-017 APK pilot then Google Play]]).
- App currently sends `kind: "unresponsive"` which the relay rejects (bug noted 2026-12-21; fixed in phase 1).
- Astra critical findings C1–C4 stay open defects (PRD §4).

## Links
[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Sahi 1.0 Astra Consult 2026-12-21]]; [[Astra review 2026-12-21]] §5
