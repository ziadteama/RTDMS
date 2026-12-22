---
title: Positioning
tags: [brand]
status: draft
created: 2026-12-21
---

# Positioning

↑ [[Brand]] | Reads [[Brand Context]] | Feeds [[Messaging]], [[Voice and Tone]]

## 01 Category definition
- **Stated category**: driver monitoring system (DMS). Engineers say this; drivers never do, and it evokes employer surveillance.
- **Actual category**: what a driver compares against: a dashcam, a phone app, or "nothing, I'll just drink coffee".
- **Opportunity category**: **the personal co-driver**: a private companion that stays awake when you can't. It sits between "recorder" (passive) and "monitor" (someone else's).
- **Recommendation**: frame as a *co-driver / driver-awareness companion*. Say "driver monitoring" only in technical docs.

## 02 Competitive map (described)
Axes: **Who it answers to**: employer/vendor cloud ← → the driver alone. **What it does**: records the past ← → acts on the present.

- **Consumer dashcams** (Nextbase, Garmin, 70mai, VIOFO): records the past; mostly local. Free local control, paid LTE tier (~$10/month) for remote features; barely any driver-state detection; repeated pairing failures.
- **Fleet DMS** (Netradyne, Samsara, Motive): acts on the present, but answers to the fleet. Cloud-paired camera, score as coaching for someone else.
- **Phone crash detection** (Pixel, Apple, Life360): reactive, phone-only, platform cloud. Egypt is not on Google's supported list; Apple status unverified.
- **Insurer telematics**: scoring owned, worst trust record in the category.
- **Sahi**: acts on the present, answers only to the driver. The unclaimed corner is **present-tense protection that is private**.

## 03 Positioning territory
- **The Space**: staying awake is something you do *with* a trustworthy companion, not under watch.
- **The Audience Owned**: Egyptian drivers of their own cars who do long or night drives, and the family who worry.
- **The Competitive Moat**: Trust is architectural, not a promise. Video is processed on the unit and stays there; there is no account to harvest; the business has no subscription to defend. A fleet vendor can't copy it without abandoning its buyer (the employer). A dashcam maker can't without building driver-state AI. A phone giant doesn't serve the Egyptian in-cabin case.

## 04 Positioning statement
**Formal.** For Egyptian drivers who spend long, tiring hours behind the wheel, Sahi is the co-driver that catches drowsiness and distraction before they become a crash and tells your family if one happens, because it watches on your own device, with no fee, no account, and no video leaving the car.

**Strategic (internal).** Own *private, present-tense driver protection* in a market split between passive recorders and employer-facing surveillance. Win on trust proof, not feature count.

**Human (public).** "Sahi means awake. It watches so you don't have to fight sleep alone, and it's yours: no subscription, no account, no one else watching."

## 05 Proof points (what is real today vs. needs proof)
1. **No fee, no mandatory account.** Product decision; verifiable. Competitors: paywalled remote features, forced logins (BlackVue, Nextbase).
2. **Processing on the unit.** Vision runs on Pi 5 + Hailo; video, landmarks and HR never go to a cloud. Cloud is used only for SOS and push, and coordinates are deleted after 24 h (Build Plan).
3. **Graded, learnable alerts.** Buzzer ladder from short beep to continuous; one-tap "this alert was wrong".
4. **Explainable score.** Every trip score shows its reasons; never shared with anyone.
5. **SOS you can interrupt.** Countdown with a 96 dp "I'm OK", then SMS to contacts and push to contacts with the app.
6. **Needs evidence before claiming:** accuracy (85–90% target), false-alarm rate, latency (<500 ms). Not yet measured on real drivers. Do not publish numbers until they are.

## 06 What Sahi refuses to be
- Not for fleets that want to rank their drivers. Sahi never shares a score with anyone but the driver.
- Never competes on the cheapest camera or the longest feature list.
- Does not try to be a dashcam, a navigation app, or an insurer's scoring tool.
- Does not promise to prevent crashes. It warns early; the driver remains responsible.

## 07 Positioning in one sentence
Sahi is the private co-driver for Egyptian drivers: it watches for sleep and distraction on your own device and tells your family if the worst happens.

## Red flags to watch
- "Premium" can drift into gadgetry. Premium means calm and trustworthy, not loud.
- "Private" is only credible while SOS cloud use is stated plainly (assumption — confirm the exact wording with the SOS design).
- Audience is narrow on purpose; avoid "everyone who drives".
