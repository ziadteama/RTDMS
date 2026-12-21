---
title: "ADR-013 SOS by SMS to every contact plus push, no WhatsApp"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: "[[ADR-012 WhatsApp SOS via Baileys]]"
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Sahi 1.0 Astra Consult 2026-12-21]]"
---

# ADR-013 SOS by SMS to every contact plus push, no WhatsApp

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
The Baileys relay carries ban risk and the user is building a polished full product app (Sahi 1.0).

## Decision
No WhatsApp. SOS = an SMS to every contact plus a push notification to contacts who have Sahi, via Sahi's cloud. `relay/` is reused as the cloud SOS service. Egyptian rules on automated emergency messages are not a planning constraint (user, 2026-12-21).

## Alternatives considered
- Keep WhatsApp: rejected.
- SMS only: loses delivery confirmation for app users.

## Consequences
- **Open:** primary SMS path phone-native (Claude's recommendation) vs cloud provider (astra's); SOS countdown 30 s vs 45 s (45 s was the 2026-11-21 default, D10).
- App currently sends `kind: "unresponsive"` which the relay rejects (bug noted 2026-12-21).

## Links
[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Sahi 1.0 Astra Consult 2026-12-21]]
