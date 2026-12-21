# Safety / SOS app reviews: what frustrates users

**Source:** `low_crash_sos.txt`, 1–3★ reviews. **Reviews read: 1,442** (every line).
**Apps:** Life360 (271: Play 103, App Store 168) · Google Personal Safety (122, Play) · bSafe (363: Play 270, App Store 93) · Noonlight (144: Play 85, App Store 59) · Sygic (542: Play 185, App Store 357).
Sygic is a navigation app. It counts in "All" only; "Safety-only" is the other 900.
**Date range:** 2012-10-14 to 2026-12-20. Life360 and Personal Safety are all Oct–Dec 2026. bSafe is mostly 2013–2021 (29 from 2025–26). Noonlight is 2022–2026.

**Method:** keyword tagging per review (a review can carry several themes), so counts are approximate (about ±15%). Rows 11 and 12 were counted by hand.

## 1. Complaint themes, ranked

| # | Theme | All (n=1,442) | Safety-only (n=900) | Where it concentrates |
|---|---|---|---|---|
| 1 | Paywall, subscription, locked features | ~534 (37%) | ~236 (26%) | bSafe ~150 of 363; Life360 ~65; Sygic ~300 |
| 2 | Crashes, freezes, won't open | ~310 (22%) | ~186 (21%) | Sygic, bSafe, Life360 |
| 3 | Ads, upsell nags, spam notifications | ~163 (11%) | ~98 (11%) | Life360 ~58; Sygic ~245 mention prompts or add-ons |
| 4 | Login / verification-code failures | ~157 (11%) | ~127 (14%) | bSafe 79; Noonlight 22 |
| 5 | Privacy, data selling, "spyware" | ~142 (10%) | ~106 (12%) | Life360 ~52; Personal Safety ~20 |
| 6 | Support: no reply, bots | ~141 (10%) | ~75 (8%) | Sygic, Noonlight, Life360 |
| 7 | Location stale or wrong place | ~133 (9%) | ~63 (7%) | Life360 ~43; bSafe (older) |
| 8 | Driving / arrival records wrong | ~104 (7%) | ~33 (4%) | Life360 ~25 |
| 9 | Forced install / cannot uninstall | ~92 (6%) | ~72 (8%) | Personal Safety 30 of 122 (25%) |
| 10 | Battery drain, background kill, heat | ~61 (4%) | ~36 (4%) | Life360 ~22; Sygic ~25 |
| 11 | **Accidental / false SOS, alarm, police dispatch** | **36 (2.5%)** | **36** | Noonlight 27 of 144 (19%); bSafe 7 |
| 12 | **Crash detection or SOS not sent / not answered** | **16 (1.1%)** | **16** | Life360 4, Noonlight 5, bSafe 5, Personal Safety 2 |

Rows 11–12 are few but the most serious. Also: 45 Life360 reviews (Dec 2026) are Tile owners angry at being forced into Life360.

### Quotes

**1. Paywall**
- bSafe, Play, 2019-08-29 [old]: "presses SOS, only to find it actually lies behind a paywall."
- Life360, App Store, 2026-12-15 [recent]: "they're starting to lock everything behind paywalls now."

**2. Crashes / won't open**
- Life360, App Store, 2026-11-29 [recent]: "6 times out of 10 it’s doesn’t open or immediately crashes"
- Sygic, Play, 2026-10-22 [recent]: "Crashes when starting. Just updated. Now it won't open."

**3. Ads / notification spam**
- Life360, App Store, 2026-11-27 [recent]: "The app is now giving push notifications for advertisements."
- Life360, App Store, 2026-12-15 [recent]: "Support confirmed that you can’t turn these useless notifications off."

**4. Login / verification**
- bSafe, Play, 2025-10-02 [recent]: "I tried otp but they are showing that number is not valid"
- Noonlight, Play, 2026-10-22 [recent]: "app doesn't send verification code and setup fails."

**5. Privacy / data**
- Life360, Play, 2026-12-19 [recent]: "Life360 is KNOWN for selling personal data and tracking information"
- Personal Safety, Play, 2026-11-10 [recent]: "it's nothing but spyware that nobody asked for"

**6. Support**
- Life360, App Store, 2026-12-15 [recent]: "I have been waiting a week now for them to reach out to me"
- Noonlight, App Store, 2026-04-03 [recent]: "the chat support never responded"

**7. Location**
- Life360, App Store, 2026-11-28 [recent]: "It said my little cousin was at Walmart when she was actually walking through my front door."
- bSafe, Play, 2020-01-11 [old]: "it shows the device location from days ago."

**8. Driving / arrival records**
- Life360, App Store, 2026-11-28 [recent]: "false reports of trips never taken with like 350 miles in 5 minutes."
- Life360, App Store, 2026-12-17 [recent]: "saying I’m driving when I’m literally at home doing absolutely nothing."

**9. Forced install / uninstall (Personal Safety)**
- Play, 2026-12-06 [recent]: "undesired app added without permission post purchase."
- Play, 2026-11-25 [recent]: "I am unable to uninstall this app."

**10. Battery / background**
- Life360, Play, 2026-12-17 [recent]: "the app woke up over 1444 times a day"
- Sygic, Play, 2026-09-07 [recent]: "the app was draining my battery at a rate of 1% every 5 minutes"

**11. Accidental / false SOS**
- Noonlight, Play, 2023-07-13 [old]: "it did this when I never even touched the app" (police dispatched from an alarm)
- Noonlight, App Store, 2025-06-05 [recent]: "my phone was in my pocket jostling around and it really did send the police"
- Noonlight, App Store, 2022-10-08 [old]: "Never did I so much as open the app and the cops still showed up to my door."

**12. Crash detection / SOS not delivered**
- Life360, Play, 2026-12-20 [recent]: "I never got a call. I found out hour and half later from his passengers parents"
- Life360, App Store, 2026-12-15 [recent]: "“Crash detection“ DOES NOT WORK!"
- bSafe, Play, 2019-05-03 [old]: "It doesn't send alerts when I turn on the SOS."

**Countdown / cancel (Noonlight, not ranked)**
- Noonlight, App Store, 2022-05-01 [old]: "they called me one second after so there was no chance to cancel."

## 2. Lessons for Sahi

1. **Accidental triggers are the top design risk.** Most of the 36 false-SOS reviews are pocket or knock activations that dispatched police. Require a deliberate start for the countdown, suppress triggers when the phone was pocketed or never woke, and guard the 8 s eyes-closed SOS the same way. Log each trigger with its reason.
2. **Cancel must work in every state.** Users could not cancel once they noticed, and some got no chance at all. Put "I'm OK / False alarm" on the lock screen and in the notification, and make one cancel stop all pending SMS.
3. **Silent crash-detection failure destroys trust.** Life360 users learned after the fact that a crash went unreported. Show a visible "crash detection armed" state, run a daily self-test, and alert the driver when the background service is killed or a permission is revoked.
4. **Prove delivery, don't assume it.** bSafe users reported SOS notifications that were wrong or missing. Show per-contact SMS status with timestamps, retry failed sends, and warn when SMS permission or SIM is missing.
5. **Plan for background kills on realme.** Life360 users report constant wake-ups and Sygic users report battery drain. Detect battery-optimisation restriction at each start, give a one-tap fix, and keep phone-side work small (the Pi does vision; the phone receives events).
6. **Keep SOS free and stop nagging.** Paywalls were the largest theme (37% of all reviews, 26% safety-only). bSafe locked SOS behind a subscription, and Life360 moved features to Gold. Never gate SOS, crash detection or emergency contacts, and never show upsell or ad screens over the driving screen.
7. **Mark trip-data quality.** Life360 drive records ("Shows driving at 125mph") were presented as fact. Tag low-confidence trips, let users report a wrong trip, and keep those out of the safety score.
8. **Privacy and the OTP path.** Users cite data selling, hard or impossible account deletion, and forced preinstalls. Say what leaves the phone (SMS and the WhatsApp relay only), offer one-tap deletion of local trips and contacts, and do not require an account or OTP for the offline SOS path. OTP failures were about 11% of all reviews.

*Counts include a few off-topic reviews (e.g., Santa tracking) that the keyword pass could not separate. One incoherent review was read and excluded.*
