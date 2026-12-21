---
title: "ADR-021 Heart rate is stored on the phone by default, with a clear disclosure and a delete control"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Astra review 2026-12-21]]; [[Astra review 2026-12-21]] §3"
---

# ADR-021 Heart rate is stored on the phone by default, with a clear disclosure and a delete control

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
The app's setting `saveTripHeartRate` defaults on, and heart-rate samples are written to the phone's `hr` table (`settings.ts:61`, `services/trips.ts:101–104`, `state/db.ts:97–100`). The security note had described heart rate as transient. The Pi stores no heart data ([[ADR-014 Cloud for SOS push only on-device data]]).

## Decision
Keep **heart rate stored on the phone by default** (trip charts and recap use it). Show a plain-words disclosure at consent and in Settings → Privacy, and give the driver a control to turn it off and to delete stored heart-rate data. Heart rate never goes to the cloud and the Pi stores none.

## Alternatives considered
- Off by default: loses trip heart-rate context for most drivers.
- Transient only: contradicts the code today.

## Consequences
- The data inventory in doc 10 lists heart rate as stored on the phone.
- The Project 1 ethics line "no persistent biometric storage" needs an exception note: on-device, user-controlled, deletable (assumption — confirm with the supervisor).
- Build: add the disclosure text and a delete-heart-rate action.

## Links
[[10 Security Privacy and Compliance]] §3; [[04 PRD - SRS]] NFR-9; [[ADR-005 Heart rate is not a fatigue detector]]
