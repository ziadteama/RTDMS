# Driving-telematics app complaints: Progressive, Root, Allstate, State Farm

**Apps:** Progressive (Snapshot), Root: Better car insurance, Allstate Mobile (Drivewise), State Farm (Drive Safe & Save).
**Reviews read:** 615, every line of `reviews_raw/low_telematics.txt`, all 1–3 stars. Play 264, App Store 351. Allstate 211, Root 185, State Farm 155, Progressive 64.
**Date range:** 14 Feb 2025 – 19 Dec 2026. Quotes carry dates; 2025 items are marked old.

**Method:** hand tally from one full read. Counts are approximate. A review can hit several themes, so percentages sum above 100%.

## Complaint themes (ranked by approximate frequency)

**1. General insurance: claims, billing, service, cancellation (~110, ~18%; not telematics, grouped).** Mostly Root and Progressive. No human to reach, slow or denied claims, cancellations that still charge.
- "they refused and literally laughed on the phone" (Root, App Store, 2026-10-09)
- "Got into an accident and customer service has been extremely unhelpful." (Root, Play, 2025-12-02, old)

**2. Crashes, login lockouts, verification loops, device support (~90, ~15%).** Worst on Allstate and State Farm. Allstate had an outage and crash wave in Nov–Dec 2026. Reviewers say lockouts block proof of insurance at checkpoints.
- "App constantly crashes on startup after installing update" (Allstate, Play, 2026-11-25)
- "Log in requires a password reset EVERY TIME." (State Farm, Play, 2026-12-08)

**3. Premium rises linked to driving data, or unexplained (~73, ~12%).** About 45 are Root. Reviewers see "no reason" and "secret" calculations.
- "always held a 10/10 on driving and yet my insurance just kept going up every 6 months" (Root, Play, 2026-03-10)
- "Scores are just an excuse to increase your rates." (Allstate, Play, 2026-11-19)

**4. Trips not recorded, or silently stopped (~50, ~8%; Allstate, State Farm).** Trips vanish for weeks with no warning. Diagnostics say "OK" and nothing records.
- "Drivewise works when it wants to. recorded. every trip for 3 months then stopped" (Allstate, Play, 2026-12-03)
- "I haven't had a trip recorded sine the end of September" (State Farm, App Store, 2026-10-07)

**5. Battery and background drain, storage (~50, ~8%; all apps).** Tied to always-on location and background running.
- "the app kills your battery and constantly gets your location" (Root, Play, 2025-12-22, old)
- "This app works great but it absolutely crushed my phones battery." (State Farm, App Store, 2026-08-12)

**6. Hard-braking, sharp-turn, acceleration penalties (~46, ~7%; State Farm, Progressive).** Hybrid regen braking, potholes, speed bumps, legal stops, on-ramps. "Too sensitive" is the common line.
- "Snapshot "hard braking" is way too sensitive." (Progressive, Play, 2026-12-18)
- "A legal stop at a traffic light is being routinely flagged as a hard stop!" (State Farm, App Store, 2026-12-04)

**7. Phantom trips while not driving (~45, ~7%; Root, Allstate).** Home, bed, mower, walking, rideshare, bike, train.
- "Tracks me on my riding mower, golf cart" (Allstate, Play, 2026-11-26)
- "the app would turn on while not driving" (Root, Play, 2025-10-25, old)

**8. No way to dispute events, no human help (~45, ~7%; all apps).**
- "can't even call them for help, they want you to use the app while your on the phone with them" (Root, Play, 2025-10-11, old)
- "Help is near nonexistent & worthless." (Allstate, Play, 2026-12-03)

**9. Phone-use false flags (~40, ~7%; all apps).** Mounted, locked, charging, or hands-free phones still count.
- "My phone sits on the MagSafe charger untouched" (Allstate, App Store, 2026-12-08)
- "Phone use is registered even though I never touch my phone" (Progressive, Play, 2026-12-04)

**10. Privacy, always-on location, "surveillance" (~40, ~6%; State Farm, Root).**
- "I refuse to allow any app or persons to know my location 24 hours a day." (State Farm, App Store, 2026-11-14)
- "this app tracks you even with permissions off" (Root, Play, 2025-12-31, old)

**11. Passenger trips counted as the driver (~38, ~6%; all apps).** Edits do not stick or revert. Shared cars and CarPlay make it worse.
- "No matter how many times I try it still shows I was the driver" (Allstate, Play, 2026-11-29)
- "they assume YOU are the driver" (State Farm, App Store, 2026-10-24)

**12. Notification spam, "checking for a trip" alerts (~32, ~5%; all apps).**
- "Constantly telling me it is looking for me to drive while I'm sitting at my desk working." (Allstate, Play, 2026-11-05)
- "it goes on in the middle of the night looking to connect to nearby devices" (State Farm, Play, 2026-12-16)

**13. Root's driving test before a firm quote (~25, ~4% overall, ~14% of Root).** Root only. Users cannot see a final price until they pay and finish a test.
- "Must buy policy to do the driving test!" (Root, App Store, 2026-07-23)

**14. Wrong speed-limit or speeding flags (~10, ~2%; Allstate).**
- "This app will tell you that you are speeding 15-25 over the speed limit when you’re not." (Allstate, App Store, 2026-05-08)

**Per app:** Allstate = recording gaps, phone and phantom flags, passenger attribution, Nov–Dec 2026 outage. Root = rate rises after the test drive, phantom trips, no human help. State Farm = braking and turn scoring, always-on location, battery, login. Progressive = Snapshot braking and phone flags, rate rises.

## Lessons for Sahi's trip and score design

1. **Show trip state and say when trips are missed.** Display "recording / not recording / why" and notify on a gap. Silent gaps and "OK" diagnostics that record nothing are the top trust breaker.
2. **Default to "not the driver" unless the unit or Bluetooth confirms it.** Offer one-tap passenger marking from the trip card, bulk edits, and edits that persist. Passenger trips must not reach the score.
3. **Score phone use only on in-car evidence.** Count it only when the unit's phone detection fires while moving. Never count parked, mounted, charging or hands-free phones, and show the evidence per event.
4. **Make every deduction explainable and disputable.** Show the event, the measured value (decel, speed), the time, and a one-tap dispute ("legal stop", "road hazard", "not me"). Exempt potholes and regen braking where the data allows. One event should not swing the score hard.
5. **Keep the score from becoming a hidden price.** Sahi has no insurer, which removes the biggest anger driver. State plainly that the score goes to no insurer or buyer, publish what it measures, and do not make users wait through a long test before anything shows.
6. **Keep the background footprint small.** Reviewers reject always-on location, battery drain and storage bloat. Start trip detection from the unit's BLE link or motion activity, not continuous GPS. Request "always" location only when needed, with a reason. Show battery use in settings.
7. **Limit notifications to what matters while driving.** No "looking for a trip" pings when parked or at night. One persistent status, quiet hours, and no non-safety alerts during a trip.
8. **Keep emergency access offline and login-free.** Several reviews say lockouts stopped them showing proof of insurance at a checkpoint. Sahi's SOS and key driver info should work with no login, no network and no update, and the app should fail soft if the unit or Bluetooth is down.
