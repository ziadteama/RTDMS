---
title: "ADR-019 Push carries the alert only; name and location are fetched after sign-in"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Astra review 2026-12-21]]; [[Astra review 2026-12-21]] §3"
---

# ADR-019 Push carries the alert only; name and location are fetched after sign-in

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
The HLD draft sent driver name, kind and location through FCM, while the security note required an ID-only push. Lock-screen previews and Google's push infrastructure would otherwise see the driver's name and position.

## Decision
The push payload carries **only the alert** (an emergency id and a generic "Emergency alert" title). The contact's app fetches the driver's name and location over the authenticated API after the contact is signed in. SMS still carries plain coordinates (it is link-free, [[ADR-015 Link-free SOS SMS]]).

## Alternatives considered
- Full content in push: faster for the contact, but exposes name and location to the push provider and the lock screen.

## Consequences
- Offline or signed-out contact: shows only the generic alert until sign-in; the SMS still carries the location. Define the offline presentation in the UX flow (assumption — confirm).
- Needs an authenticated emergency-detail endpoint in `sos-service-v2`.

## Links
[[10 Security Privacy and Compliance]] THR-9; [[06 HLD - Architecture]] TB-5
