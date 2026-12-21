---
title: "ADR-012 SOS via WhatsApp first (Baileys relay), SMS as backup"
tags: [product-docs, adr]
status: superseded
date: 2026-11-22
supersedes: null
superseded_by: "[[ADR-013 SOS by SMS plus push no WhatsApp]]"
owner: unassigned
created: 2026-12-21
sources: "[[WhatsApp SOS Relay]]; [[Project Log 2026-11]] (D13, D14, D22)"
---

# ADR-012 SOS via WhatsApp first (Baileys relay), SMS as backup

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** superseded (by ADR-013) · **Date:** 2026-11-22

## Context
The user wanted the crash SOS to reach contacts with a link, delivery receipts and data-based delivery.

## Decision
Send SOS over WhatsApp first through a team relay in `relay/` using the unofficial Baileys library, with SMS as backup. Ban risk accepted by the user (D13). Relay ran as a systemd user service on the dev machine, reached over Tailscale (D14, D22).

## Alternatives considered
- SMS only: needs no data, but carriers filter content.

## Consequences
- Verified end to end with real messages (2026-11-22). Unofficial library: ban and logout (401) risk; one logout occurred. **Superseded 2026-12-21** by [[ADR-013 SOS by SMS plus push no WhatsApp|ADR-013]].

## Links
[[WhatsApp SOS Relay]]; [[Project Log 2026-11]] (D13, D14, D22)
