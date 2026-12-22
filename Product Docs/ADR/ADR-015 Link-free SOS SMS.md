---
title: "ADR-015 SOS SMS is link-free: plain coordinates, one part"
tags: [product-docs, adr]
status: accepted
date: 2026-11-22
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[WhatsApp SOS Relay]]; [[Project Log 2026-11]] (D12, evidence table)"
---

# ADR-015 SOS SMS is link-free: plain coordinates, one part

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-22

## Context
In a real test, an SMS with plain coordinates arrived; the same text with a Maps link did not, to the same Vodafone recipient.

## Decision
The SOS SMS carries no link: plain coordinates, one SMS part, ≤160 characters (D12).

## Alternatives considered
- Include a Maps link: dropped in our test.

## Consequences
- Verified once only; whether the carrier or the recipient filtered it is unconfirmed. Retest before relying on it. Applies to the SMS path in ADR-013.

## Links
[[WhatsApp SOS Relay]]; [[Project Log 2026-11]] (D12, evidence table)
