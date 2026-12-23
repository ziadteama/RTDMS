---
title: "ADR-023 Alerts speak recorded Egyptian Arabic; screens stay English"
tags: [product-docs, adr]
status: accepted
date: 2026-12-23
supersedes: "[[ADR-008 Consumer end-user product English only]] (spoken alerts only)"
superseded_by: null
owner: unassigned
created: 2026-12-23
sources: "owner decisions 2026-12-23; app/assets/voice/README.md"
---

# ADR-023 Alerts speak recorded Egyptian Arabic; screens stay English

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-23

## Context
Alerts used the phone's English text-to-speech, which sounds robotic and is not how the drivers speak. [[ADR-008 Consumer end-user product English only]] made the whole app English only.

## Decision
The alert lines and the SOS countdown are spoken in Egyptian Arabic, from nine clips recorded once with ElevenLabs and shipped in the app. The owner chose the voice ("Laila", a woman) and approved the wording of the lines. The clips have been heard on a laptop, not yet on a phone.

- The voice is a friend in the passenger seat: warm for small slips, calm and firm for danger. It never shouts, because a sudden shout can startle a driver. Lines are direct orders ("look ahead", "put the phone down"), not "let's".
- If a clip has not started after 0.5 s, the phone's English voice says the line. Vibration, notification and SOS never wait for audio.
- Orders use the masculine form, the usual default in Egyptian Arabic.
- Screens stay English, including the "I'm OK" button. Two-language support is later work (SAH-60).

## Alternatives considered
- Generating speech while driving: needs internet, costs money per alert and adds delay.
- The phone's own Arabic voice: depends on the phone, formal and robotic.
- A voice for "Are you OK?" over the crash siren: later. It is separate native code, and its words must not contain an OK word («تمام», «كويس»), or the phone could hear itself and cancel the SOS.

## Consequences
- The SOS voice says «أنا تمام» while the button reads "I'm OK" until SAH-60.
- The clips were made on the free ElevenLabs plan, which has no commercial licence. Re-record on a paid plan before real users.
- Changing a line means recording it again (`app/assets/voice/README.md`).
- Calibration prompts and the crash siren question "Are you OK?" still use the phone's English voice.

## Links
[[ADR-008 Consumer end-user product English only]]; [[04 PRD - SRS]] FR-ALT-2; SAH-61, SAH-60
