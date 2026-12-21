---
title: "ADR-014 Cloud hosting allowed for SOS and push; trips, biometrics and footage stay on device"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Project Log 2026-11]] (D26); CLAUDE.md (Ethics)"
---

# ADR-014 Cloud hosting allowed for SOS and push; trips, biometrics and footage stay on device

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
Project 1 ethics: local/edge only, nothing sent to the cloud. Cross-phone SOS and push cannot work without a server.

## Decision
Cloud hosting is allowed for SOS and push only. Trips, biometrics (heart data) and footage stay on the device; the Pi stores no heart data by default (D26). Detection, fusion and video remain local.

## Alternatives considered
- Fully offline: cannot push to contacts.
- Cloud trip sync: not chosen.

## Consequences
- Report ethics wording ("nothing sent over Wi-Fi/Bluetooth to the cloud") must be updated to say this exception.
- Threat model should cover the cloud service (assumption — confirm).

## Links
[[Project Log 2026-12]]; [[Project Log 2026-11]] (D26); CLAUDE.md (Ethics)
