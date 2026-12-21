---
title: "ADR-020 Watch "I'm OK" cancel is disabled until an authenticated, incident-bound wearable identity exists"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Astra review 2026-12-21]]; [[Astra review 2026-12-21]] C3"
---

# ADR-020 Watch "I'm OK" cancel is disabled until an authenticated, incident-bound wearable identity exists

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
Astra finding C3: Garmin writes on the Pi are handled separately from phone authentication, and `app/src/services/watch-ack-cancel.ts` cancels every pending incident on an ACK. A stale or spoofed ACK could suppress an unrelated emergency.

## Decision
Disable watch-ACK cancellation of SOS countdowns (and keep its role as a response signal in the unresponsive timer reviewed separately) until an **authenticated wearable identity** exists and an acknowledgement is **fresh and bound to one specific incident**. The driver still cancels on the phone.

## Alternatives considered
- Keep today's behaviour: risks cancelling a real emergency.
- Cancel only the latest incident: still unauthenticated.

## Consequences
- Lower convenience for a driver who cannot reach the phone; the countdown completes unless cancelled on the phone.
- Needs wearable identity binding, freshness window and incident id in the contract (CR to `contracts/pi-link`).
- Known defect until fixed: PRD C3 in the traceability table.

## Links
[[10 Security Privacy and Compliance]] THR-18, HAZ-1; [[04 PRD - SRS]] FR-ALT-7
