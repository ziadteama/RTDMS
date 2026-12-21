---
title: Voice and Tone
tags: [brand]
status: draft
created: 2026-12-21
---

# Voice and Tone

↑ [[Brand]] | Reads [[Brand Context]], [[Positioning]] | Pairs with [[Visual Identity Brief]]

## 01 Voice overview
Sahi talks like a calm, competent co-driver who is also a friend: it says what is happening, what it did, and what you can do, in as few words as the moment allows. It is warm without chatter, confident without hype, and never blames you. When the road demands attention it goes nearly silent; when you're parked it can be gentle and a little human. English only in the UI (assumption — confirm), with the occasional Arabic touch reserved for brand moments, never for instructions.

**Voice essence:** Sahi sounds like a calm friend in the passenger seat: *awake, plain, and kind*.

## 02 Tone dimensions
- **Formality: casual ←●——→ formal.** Casual-plain, never slangy. "Your Sahi unit isn't connected." / not "Device connectivity error."
- **Energy: calm ●——→ energetic.** Calm everywhere. Urgency is carried by colour, sound and brevity, never by caps or exclamation.
- **Humour: serious ●——→ witty.** Serious by default; a light touch is allowed only when parked and nothing is wrong (trip recap, empty states). Never during an alert or SOS.
- **Expertise: accessible ←●→ authoritative.** Accessible, with honest precision. "You blinked slowly 14 times in 10 minutes." Never "PERCLOS 0.31".
- **Warmth: distant ——●→ intimate.** Warm, not intimate. Care for the driver and their people; no pet names, no fake friendship.

## 03 Voice qualities
**Awake.** Present-tense, specific, short. *Do:* "Eyes closing. Take a break soon." *Don't:* "Our system has detected a potential fatigue-related event."

**Calm.** No exclamation marks, no caps, no emoji. *Do:* "Possible crash. Sending help request in 10." *Don't:* "ALERT!!! CRASH DETECTED!"

**Candid.** Say what Sahi knows, doesn't know, and got wrong. *Do:* "I couldn't see your face for 8 seconds, so monitoring paused." *Don't:* "Something went wrong."

**Caring, not nagging.** Support the driver, never scold. *Do:* "A short stop helps. Next services in 12 km." (only if navigation data exists; assumption — confirm) *Don't:* "You're driving dangerously."

**Respectful of privacy.** Always say where data lives. *Do:* "Stays on your phone." *Don't:* "We may share data with trusted partners."

## 04 Vocabulary
**Words we use:** awake, sahi, your Sahi unit, break, drowsy, distracted, trip, clip, contacts, I'm OK, "stays on your phone/unit", wrong alert, reasons, steady, ready, paused, connected.

**Words we avoid:** monitor(ing) as a headline, surveillance, tracking, fatigue event, anomaly, algorithm, AI-powered, Pi, fusion, MJPEG, fps, threshold, PERCLOS, EAR, user, driver profile, penalty, violation, dangerous, warning!, game-changing, revolutionary, seamless, "oops".

**Brand-specific:** "your Sahi unit" (never "device", "Pi", "box"); "the driver" in third-person product copy, "you" in-app; "contacts" for SOS recipients; "clip" for incident video; "score" with "reasons"; the word Sahi is capitalised, never "SAHI".

## 05 Writing style rules
- **Sentences:** short. On the Drive screen ≤ 6 words per line; elsewhere ≤ 20.
- **Punctuation:** periods yes; em-dashes sparingly; exclamation marks banned, no exceptions; ellipses only for "Connecting…"; no emoji anywhere.
- **Capitalisation:** sentence case everywhere, including buttons and headings. Alert state words are Title Case single words: "Drowsy".
- **Numbers:** numerals always ("10 seconds", "3 contacts"); units spelled lightly ("12 km", "70 km/h"); tabular figures in UI.
- **Contractions:** yes ("couldn't", "you're").
- **Voice:** active; passive only to avoid blame ("Your clip was saved").
- **Humour:** parked and calm only; never about drowsiness, crashes, or the driver's behaviour.

## 06 Channel adaptations
| Channel | Tone adjustment | Example |
|---|---|---|
| Website / store listing | Warm, confident, proof-led | "Sahi means awake. It watches so you don't have to fight sleep alone." |
| Social | Human, one idea per post, never fear-based | "Long drive tonight? Take the break before the road asks for one." |
| Email / notifications | Brief, useful, no urgency tricks | "Your trip recap is ready. 92. Steady all the way." |
| Support | Plain, accountable, no scripts | "That alert was wrong, and it's on us. Here's how to tell Sahi." |
| In-app UI copy | Minimal; instruction-first; jargon-free | "Connect your Sahi unit" |

## 07 In-app microcopy rules
### Alerts (driving)
Buzzer is the primary alert; text is secondary and readable in a glance. State word + one action. ≤ 6 words. No blame, no scare.
| Situation | Do | Don't |
|---|---|---|
| Eyes closing for 2 s | "Drowsy. Take a break soon." | "WARNING: You are falling asleep!" |
| Looking away from road | "Eyes on the road." | "You were distracted for 3.2 seconds. This is unsafe." |
| Phone in hand | "Phone use. Put it down." | "Violation detected: mobile device." |
| Drinking | "Drinking while driving." (neutral state label; confirm alert wording) | "Hydration event logged." |
| Combined risk (max) | "Pull over when safe." | "DANGER! STOP NOW!" |
| Back to normal | (silence; state returns to "Alert" in green) | "Great job staying focused! 🎉" |
Voice prompts (phone speech) use the same wording, spoken once, never repeated within 30 s. (assumption — confirm)

### SOS
Plain, steady, big. The driver should never wonder what will happen next.
| Moment | Do | Don't |
|---|---|---|
| Crash detected | "Possible crash. Sending help request in 10." + giant "I'm OK" | "EMERGENCY! Calling contacts!" |
| After cancel | "Cancelled. Nothing was sent." | "SOS aborted." |
| Sending | "Sent to Mona, Dad. Waiting for a reply." (live row per contact) | "Notification dispatched." |
| Delivered / seen | "Mona got it." / "Dad read it." | "Delivery receipt received." |
| Failed to send | "Couldn't reach Dad by SMS. Trying push. Call him if you can." | "Error 503." |
| Contact receives | "Ahmed may have crashed near Banha. Last location 2 min ago. Try calling him." | "SOS ALERT FROM USER." |

### Errors and connection
Format: what happened → what Sahi did → what you can do. Never show codes or jargon.
| Situation | Do | Don't |
|---|---|---|
| Unit not found | "Can't find your Sahi unit. Check it's powered on, then try again." | "BLE scan timeout (0x08)." |
| Face not visible | "Can't see your face, so monitoring is paused. Adjust the camera." | "Detection failure." |
| App killed in background | "Sahi stopped in the background, so crash detection was off. Allow it to run always." | "Permission denied." |
| Wrong alert reported | "Thanks. Sahi will take that into account." | "Feedback submitted successfully." |

### Empty states
Calm, specific, one next step, light warmth allowed.
| Screen | Do | Don't |
|---|---|---|
| Trips, none yet | "No trips yet. Your first drive will show up here." | "Nothing here!" |
| Clips, none | "No clips. Sahi only saves one when something happens." | "No data available." |
| Contacts, none | "No one gets your SOS yet. Add someone you trust." | "Add contacts to continue." |

### Score
"Your score came from three things: 2 long blinks, 1 phone moment, steady speed." Never rank, never compare with others, never "bad driver".

## 08 Before and after
**Before:** "Anomalous PERCLOS 0.34 detected — fatigue risk elevated!"
**After:** "Drowsy. Take a break soon."
*Why:* state plus action, nothing to decode.

**Before:** "Oops! Something went wrong. Please try again later."
**After:** "Can't reach your Sahi unit. Make sure it's on, then try again."
*Why:* names the problem and the fix.

**Before:** "Get Sahi Premium to unlock your full trip history!"
**After:** "Your trips stay on your phone. All of them."
*Why:* no paywall, and a trust claim.

**Before:** "You drove poorly: 61/100."
**After:** "61. Two long blinks and a phone moment pulled it down. Tonight's drive was steady."
*Why:* explains instead of grading.

## 09 Things we never say
Fear marketing ("don't become a statistic"); guarantees ("prevents crashes", "100% accurate"); blame ("you were reckless"); hype ("world-class", "revolutionary"); false urgency ("only today"); data weasel words ("may share with partners"); competitor bashing; emoji or exclamation marks in product UI; Arabic dialect jokes about sleep.
