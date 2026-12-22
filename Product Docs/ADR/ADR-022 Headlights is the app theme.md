---
title: "ADR-022 Headlights is the app theme; the Night Road logo stays"
tags: [product-docs, adr]
status: accepted
date: 2026-12-23
supersedes: "[[ADR-016 Brand identity logo C Night Road]] (palette and typography only)"
superseded_by: null
owner: unassigned
created: 2026-12-23
sources: "[[Project Log 2026-12]]; app/docs/DESIGN.md"
---

# ADR-022 Headlights is the app theme; the Night Road logo stays

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-23

## Context
[[ADR-016 Brand identity logo C Night Road]] set the app's palette and typography from `Brand/` (Dawn Blue, Manrope, a protection dial). Youssef Medhat then built the "Headlights" design in the app (PR #103): a car whose headlight eyes mirror the driver, one coloured panel per state, trips drawn as a path, Outfit type. Two themes cannot both be the source for the 1.0 screens.

## Decision
The owner chose **Headlights** as the app theme (2026-12-23). `app/docs/DESIGN.md` and `app/src/theme/` are the source for colour, type and components. Dawn Blue, Dawn Wash, Daybreak Sand, Manrope and the ProtectionDial are not used in the app.

The logo stays concept C "Night Road" with the tagline "Stay Sahi.", coloured from the Headlights palette, replacing the open-eye icon (assumption — confirm: the owner chose the theme, and has not withdrawn the logo).

## Alternatives considered
- Brand palette and Manrope: would restyle a finished, tested design.
- Mixing both: two accents and two typefaces, no clear identity.

## Consequences
- SAH-28 (Dawn Blue, Manrope) and the dial in SAH-29 no longer apply.
- `Brand/Visual Identity Brief.md` is history for app colour and type; voice and messaging still apply.
- Parked screens get a smaller, denser scale in the wireframe redesign; `DESIGN.md` tokens follow once the wireframes are approved.

## Links
[[ADR-016 Brand identity logo C Night Road]]; `app/docs/DESIGN.md`; PR #103; [[05 UX Flows and Wireframes]]
