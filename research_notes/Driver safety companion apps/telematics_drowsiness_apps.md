# Consumer telematics scoring apps and phone-based drowsiness/distraction apps (as of Dec 2026)

Method note: searches ran through a summarizing search tool, and several primary pages could not be fetched. These were blocked or failed: Progressive FAQ (403), Dartmouth CarSafe PDF (redirected to an outage page), ACM CarSafe PDF (403), Dallas News (402), Consumer Reports (paywall), the CMT white paper (binary PDF, unreadable). Where a claim rests only on a search summary or a vendor page, it is labelled. Nothing below is from memory.

## 1. Telematics apps: which behaviours are scored, and how the score is computed and shown

### Takeaway
All the major apps score a similar core: hard braking, acceleration, cornering, speed, time of day or mileage, and phone handling. None publishes weights. Presentation is per-trip event feedback and a rolling score. The insurer apps tie the score to price, which drives most complaints. CMT, the platform behind many of them, is the most transparent about its structure.

### Cited Findings
- **Progressive Snapshot** (official pages, per search summary):
  - Hard braking is a speed drop of about 7 mph per second or more.
  - Handheld phone time counts only for app users on capable phones.
  - Snapshot also weighs daily miles and driving between midnight and 4 a.m.
  - The app uses phone GPS and sensors. The plug-in OBD device records only speed and time, not phone use.
  - If too little driving is collected, a surcharge applies at renewal.
  - Source: [Progressive Snapshot FAQ](https://www.progressive.com/auto/discounts/snapshot/snapshot-faq/) and [Snapshot details](https://progressive.com/auto/discounts/snapshot/snapshot-details/?state=AR). I could not open these directly.
  - Bankrate says speed is also noted, but Progressive's own factor list does not include it. See [Bankrate](https://www.bankrate.com/insurance/car/progressive-snapshot).
  - MoneyGeek's claim that about 20% of participants see a rate increase is unverified. See [MoneyGeek](https://www.moneygeek.com/insurance/auto/progressive-snapshot-review/).
- **Root:**
  - The test-drive app runs in the background and measures braking, turning and consistency.
  - Sensors: the accelerometer flags rapid acceleration and abrupt braking, which Root calls "two of the main factors". The gyroscope scores turn smoothness. GPS and the magnetometer also feed in. Weights are undisclosed.
  - Root calls the test drive the "primary factor" in the rate. A final score takes a few weeks.
  - A high score does not guarantee a quote.
  - Sources: [Root blog, sensors](https://www.joinroot.com/blog/how-root-knows-driver-or-passenger/), [Root test drive](https://www.joinroot.com/blog/whats-the-root-test-drive).
  - The blog URL is titled "driver or passenger", but the text I got did not explain driver-versus-passenger detection.
  - A 1–10 scale and a late-night penalty come from third-party reviews only. See [NerdWallet](https://www.nerdwallet.com/p/reviews/insurance/root-auto-insurance) in the results list.
  - A Root "test-drive-deprecated" page exists at [joinroot.com/test-drive-deprecated](https://www.joinroot.com/test-drive-deprecated/). I did not read it, so the product may have changed.
- **State Farm Drive Safe & Save** (official FAQ, the most detailed primary source obtained):
  - The app gives trip feedback on acceleration, braking, cornering, speed (8 mph or more over the limit) and phone distraction.
  - Phone distraction is flagged only when three things coincide: the vehicle is moving, the recording phone moves in the vehicle, and the screen is on.
  - The discount (up to 30%, varies by state) is based on annual mileage and basic driving characteristics, and updates at renewal.
  - The 14-day driving score is not directly tied to the premium adjustment.
  - Rates can rise: a low-mileage discount applies under 7,500 personal miles a year, and driving more can raise the premium at renewal.
  - After each trip the app shows a route map with events.
  - Source: [State Farm DSS FAQ](https://www.statefarm.com/customer-care/faqs/drive-safe-save.html).
- **Passenger-versus-driver handling:**
  - State Farm: a passenger using the recording phone can trigger a phone-distraction event. Drivers can reclassify any trip where they are the driver, which removes phone distraction from that trip's score. If several phones connect to the beacon, only the first one records. Source: [State Farm FAQ](https://www.statefarm.com/customer-care/faqs/drive-safe-save.html).
  - CMT: its App + Tag Plus option uses a windshield Bluetooth tag to separate driver from passenger at a reported 95% accuracy. The app-only variant is reported at 99% for car trips versus other transport, with no separate passenger figure. Source: [CMT DriveWell Score](https://www.cmtelematics.com/drivewell-score/). These are vendor claims.
  - Life360 records events "regardless of whether that Circle member is the one driving". Source: [Life360 support, driving events](https://support.life360.com/hc/en-us/articles/23053537048599-In-App-Driving-Events), per search summary.
- **State Farm disputes:** speed-limit errors are reviewed on request and "may take up to 30 days". Source: [State Farm FAQ](https://www.statefarm.com/customer-care/faqs/drive-safe-save.html).
- **Cambridge Mobile Telematics (DriveWell):**
  - It offers Premium Score (regulator-approved pricing model), Behavior Score (rolling two-week score for feedback) and Custom Scores.
  - It scores hard braking, harsh acceleration, cornering, speeding, screen interaction, phone motion, calls, phone mount, time of day, road type, weather and traffic. The page says scores are "traceable" to behaviours. The numeric scale and weights are not disclosed.
  - CMT claims a 2.1× crash-frequency lift and 3.2× loss-cost lift between its safest and riskiest drivers, and 21 of the top 25 US auto insurers as clients. These are vendor claims.
  - Its partner claims include 26% lower crash frequency for Discovery Insure and 18% for Aioi Nissay Dowa.
  - The app shows per-trip hard braking, distraction and speeding, and a list of recent trips.
  - Source: [CMT DriveWell Score](https://www.cmtelematics.com/drivewell-score/).
  - The DriveScore white paper says the score is averaged over a minimum of 150 miles so rare incidents are "noise". This is a search-summary quote, and I could not read the PDF. See [CMT DriveScore white paper](https://www.cmtelematics.com/wp-content/uploads/2025/02/DriveScore-white-paper.pdf).
  - CMT data in a Washington State report: about 25% of full trips had phone-motion distraction. See [WTSC/CMT, Oct 2024](https://wtsc.wa.gov/wp-content/uploads/2024/10/CMT_Washington-State-Driver-Behavior-Analysis_Oct2024.pdf).
- **Allstate Drivewise** (secondary sources only; I could not open Allstate's own help pages):
  - Tracked: speed, hard braking (defined as an 8–10 mph drop in one second per Bankrate), time of day and night driving. See [Bankrate](https://www.bankrate.com/insurance/car/allstate-drivewise).
  - Rewards: gift cards, merchandise and sweepstakes, and cash back in some locations. See [TIME review](https://time.com/personal-finance/article/allstate-drivewise-review).
  - Sources conflict on whether phone use feeds the reward and on whether Drivewise can raise rates. Verify against Allstate's terms.
  - Allstate's own study claims 25% fewer severe collisions and 44% less phone handling among users. See [Allstate newsroom](https://www.allstatenewsroom.com/?p=7506). This is a company claim.
- **Zendrive / Karma Drive:**
  - Intuit announced on June 13, 2024 that it would acquire Zendrive's technology and assets. The deal closed July 11, 2024, and Zendrive's CEO and CTO joined Credit Karma. Terms were not disclosed.
  - Zendrive is "the technology behind Karma Drive", Credit Karma's try-before-you-buy telematics product. It shows members a driving score and potential insurance discounts before they buy.
  - Karma Drive has over 6 million enrolled members and over 4 million discounted policy offers.
  - Which behaviours it scores is not listed.
  - Sources: [Credit Karma release](https://www.creditkarma.com/about/releases/credit-karma-is-accelerating-karma-drive-to-help-members-save-on-auto-insurance), [Intuit blog](https://www.intuit.com/blog/innovative-thinking/intuit-to-acquire-technology-from-zendrive/), [Zendrive blog](https://zendrive.com/blog/making-auto-insurance-affordable-intuit-signs-agreement-to-acquire-zendrives-tech).
  - I could not confirm whether Zendrive's standalone SDK/fleet business still operates in 2026. The deal covered "technology and assets".
- **Life360 (brief):**
  - Individual Driver Reports cover phone usage, high speed, hard braking and rapid acceleration, plus weekly summaries. I found no single driving score in the results.
  - Hard braking is about 8 mph or more per second. High speed is about 80 mph sustained for 30 seconds.
  - A drive needs at least 0.5 mile at over 15 mph. Monitoring pauses at 10% battery or below.
  - Source: [Life360 support, driving events](https://support.life360.com/hc/en-us/articles/23053537048599-In-App-Driving-Events), per search summary.
- **Gamification:**
  - Allstate offers rewards and sweepstakes (secondary sources above).
  - CMT markets "DriveWell Engage" around engaged drivers being safer. The page gives no streak mechanics.
  - I found no sourced detail on streaks, badges or leaderboards for the other apps.
- **Regional (Egypt/MENA):**
  - BlinkApp (Cairo, founded 2017) uses smartphone sensors and AI for driver behaviour, collision detection and reports. It raised a six-figure pre-seed round in Nov 2021 and had a contract with GIG-Egypt. I found no newer coverage. Sources: [Wamda](https://wamda.com/2021/11/blinkapp-raises-figure-pre-seed), [Enterprise](https://enterpriseam.com/egypt/2021/11/15/blinkapp-raises-six-figures-in-pre-seed-round/).
  - For Wheelz (Egypt) won an AUC Venture Lab Insurtech Challenge 2026 honour for a platform that includes driver-behaviour scoring. See [MENA Startup Digest](https://menastartupdigest.com/?p=37882).
  - Naviatx's Maslak is a fleet-oriented app that has been used in Egypt. See [The Startup Scene](https://thestartupscene.me/MenaEcosystems/Naviatx-s-Hamzeh-Ghosheh-on-Creating-Safer-Roads-From-Palestine).
  - These are B2B or insurer-facing. I found no consumer-facing Egyptian driving-score app.

### Inferences
- The shared event definitions (about 7–8 mph/s for hard braking, about 8 mph over the limit, screen-on plus phone-motion for distraction) are crude proxies. They explain the false-positive complaints below.
- CMT's structure (a two-week behaviour score for feedback versus a separate pricing score) is the clearest model for separating coaching from judgement. That fits Sahi, which has no pricing.

### Gaps
- No exact weights or scales for Snapshot, Root, Drivewise or DriveWell.
- No sourced detail on gamification (streaks, badges) beyond Allstate rewards.
- Allstate Drivewise primary terms were not read.
- Zendrive's post-acquisition standalone status is unconfirmed.

## 2. User complaints, privacy and the GM/LexisNexis case

### Takeaway
The recurring complaints are false-positive hard-braking events, trips misattributed to the wrong person or phone, and rate effects that feel opaque. The larger issue is privacy: GM, Allstate/Arity and others were accused of collecting driving data without clear consent and passing it to insurers or brokers. Regulators have acted.

### Cited Findings
- **State Farm complaints** (user reviews via a Dallas News summary and aggregators; anecdotal):
  - Reviewers report hard-braking events logged while leaving a driveway at about 5 mph, and on a snowy day.
  - Trips are missing from the app, there are second-driver or second-vehicle tracking problems, and one user saw 50% on a normal drive that scored 5 stars in the old app.
  - State Farm has moved the program into its main app, and the older standalone app no longer shows trips.
  - Sources: [Dallas News](https://dallasnews.com/news/watchdog/2024/07/15/wait-until-you-hear-what-drivers-say-about-auto-insurance-companies-safe-driving-apps), [unstar.app review roundup](https://unstar.app/blog/state-farm-app-not-working-drive-safe-save-score-2026), [Compare.com](https://www.compare.com/auto-insurance/resources/state-farm-drive-safe-and-save-review). I could not open the Dallas News article, so these come from search summaries.
- **Consumer Reports / CFA (2021):**
  - CR studied telematics at the 10 largest US insurers and called the rules "confusing and opaque", with more data gathered than necessary.
  - It said many programs penalize hard braking (commonly above 6 mph in a second) and can unintentionally encourage dangerous driving, such as avoiding braking to dodge a penalty.
  - CR and CFA sent letters asking insurers for transparency.
  - Sources: [CR/CFA advocacy letter](https://advocacy.consumerreports.org/research/consumer-reports-and-cfa-letter-calling-on-auto-insurers-to-make-telematics-programs-more-transparent-and-accountable), [CFA press release](https://consumerfed.org/press_release/consumer-reports-investigates-auto-insurance-telematics-programs-highlighting-whats-known-and-unknown-about-consumer-data-collected-and-used-by-insurers/). CR pages are paywalled, so this is from excerpts.
- **Snapshot complaints:** reviews often mention misrecorded trips and unexpected rate increases. This is secondary and anecdotal. A UK ombudsman case is mentioned in a search summary only. See [Consumer Reports telematics page](https://www.consumerreports.org/telematics) in the results.
- **GM / OnStar Smart Driver:**
  - Kashmir Hill's New York Times investigation (March 2024) reported that GM sent detailed trip data to LexisNexis and Verisk.
  - Insurers used it to set rates. Owners said they were enrolled without clear disclosure.
  - GM stopped sharing with the two brokers on March 20, 2024, and later discontinued Smart Driver.
  - Federal lawsuits followed.
  - These details come from secondary coverage. I did not open the NYT original. Sources: [IAPP](https://iapp.org/news/a/general-motors-shared-drivers-data-with-insurance-companies), [Edmunds](https://edmunds.com/car-news/gm-killed-program-that-sold-driving-data-to-insurance-companies.html), [Yahoo/NYT summary](https://autos.yahoo.com/nyt-learns-gm-car-buyers-210200696.html).
  - **FTC:** the FTC proposed an order in January 2025 and finalized it on January 14, 2026. It bars GM and OnStar from sharing certain geolocation and driver-behaviour data with consumer reporting agencies for five years, requires affirmative express consent, and runs 20 years. Sources: [FTC press release](https://ftc.gov/news-events/news/press-releases/2026/01/ftc-finalizes-order-settling-allegations-gm-onstar-collected-sold-geolocation-data-without-consumers), [TechCrunch](https://techcrunch.com/2026/01/14/the-ftcs-data-sharing-order-against-gm-is-finally-settled/).
- **Allstate / Arity:**
  - Texas AG Ken Paxton sued Allstate and Arity in January 2025. The suit alleges collection, use and sale of driving data on more than 45 million people without consent. The data includes location, speed, braking, late-night driving and phone use.
  - It alleges the data was collected through third-party apps such as Life360, GasBuddy and Fuel Rewards. It was the first state suit under a comprehensive privacy law.
  - Sources: [Texas AG](https://www.texasattorneygeneral.gov/news/releases/attorney-general-ken-paxton-sues-allstate-and-arity-unlawfully-collecting-using-and-selling-over-45), [WilmerHale](https://www.wilmerhale.com/en/insights/blogs/wilmerhale-privacy-and-cybersecurity-law/20250121-texas-ag-brings-first-ever-lawsuit-under-a-state-comprehensive-privacy-law), [PIRG on Arity](https://pirg.org/resources/allstate-arity-selling-data/).
  - These are allegations. I did not find the case's current status.
- **Battery drain:** I found no sourced battery-drain complaints for telematics apps in the results.

### Inferences
- "Data goes to insurers" is the dominant trust failure. Sahi's local-only, no-cloud design is a direct differentiator and worth stating plainly in the UI.
- A passenger's phone use hurting a driver's score, and braking in an emergency being penalized, are the concrete "unfair" cases to design against.

### Gaps
- No Reddit r/Insurance threads were retrieved (the search tool returned none).
- No sourced battery-drain data.
- No quantified rate-increase statistics from a primary source.

## 3. Phone-based drowsiness/distraction apps: methods, claims, why they struggled

### Takeaway
Early apps used reaction tests and timers (Anti Sleep Pilot). Newer ones use the front camera for eye closure. I found no independent accuracy evaluation of any commercial app. Store listings are vendor-authored. Adoption barriers are plausible but largely unsourced.

### Cited Findings
- **Anti Sleep Pilot (ASP Technology, Denmark):**
  - It uses periodic reaction-time tests that the driver answers by tapping, plus a short baseline assessment. Inputs include driving duration, time of day and reaction times, and one report says 26 factors. GPS and the accelerometer detect breaks.
  - It was priced at about $19.99 in 2011 reports.
  - Optalert's critique: reaction-time apps cannot separate drowsiness from distraction, and self-assessment of impairment is unreliable.
  - Current maintenance status unknown (I did not verify).
  - Sources: [Edmunds](https://www.edmunds.com/car-technology/automotive-apps/automotive-app-of-the-week-anti-sleep-pilot.html), [Optalert](https://www.optalert.com/?p=1566), [AppAdvice](https://appadvice.com/app/anti-sleep-pilot/394081749).
- **Camera apps (store listings; vendor claims):**
  - SleepSafe (Play) monitors the eyes with the front camera. Drowzy (Play) says it does not guarantee accident prevention. Drowsy Driving Alert (iOS) advises landscape mounting and a clear view of the face.
  - Listings give no accuracy or false-alarm data. Sources: [SleepSafe](https://play.google.com/store/apps/details?id=com.driveralert), [Drowzy](https://play.google.com/store/apps/details?id=app.drowzy.drive), [Drowsy Driving Alert](https://apps.apple.com/us/app/id1530140693).
  - I could not read Play Store reviews, so complaints about battery, heat, mounting and night use are not sourced.
- **"Drive Awake", "SafeDrive", "Drowsy Driver":** I found no reliable page for these specific names.
- **Android Auto / Google Maps:** I found no drowsiness feature. The search surfaced a live speedometer and speed limit display, US hazard reporting from the car screen, and speed-limit display on cars with Maps built in. Sources: [Google Maps built-in help](https://support.google.com/maps/answer/9808924), [Digital Trends](https://www.digitaltrends.com/cars/google-maps-on-android-auto-will-show-your-speed-and-traffic-alerts-even-with-no-destination-set/). I did not check the Pixel or Android Safety Check crash features.
- **Research prototype, CarSafe (Dartmouth, MobiSys 2013):**
  - The front camera tracks head pose, eyes and blinks. The rear camera detects following distance and lane drift.
  - Phones of the era could not run both cameras at once, so it switches between them, which creates a blind spot partly covered by GPS and inertial sensors.
  - A 12-driver field trial reported overall precision of 83% and recall of 75% for five dangerous driving conditions. Reviews note accuracy loss with glasses, sunglasses and changing lighting.
  - Sources: [MobiSys paper listing](https://dblp.org/rec/conf/mobisys/YouLCWCBMCLTC13), [Dartmouth news](https://home.dartmouth.edu/news/2012/09/dartmouth-smartphone-app-targets-driver-safety), [AMiner abstract](https://www.aminer.org/pub/5390baa120f70186a0f3845f/carsafe-app-alerting-drowsy-and-distracted-drivers-using-dual-cameras-on-smartphones). Per-event accuracy, battery and CPU figures are unverified because the paper PDF could not be read. The ACM copy is at [dl.acm.org](https://dl.acm.org/doi/pdf/10.1145/2462456.2465428).
- **Later academic work (found, not read in depth):**
  - D3-Guard (2025) is an acoustic smartphone drowsy-driving detector: [arXiv](https://arxiv.org/pdf/2503.23393).
  - An Android CNN on-device drowsiness model: [arXiv](https://arxiv.org/pdf/2002.03728).
  - A wearables-based drowsiness paper: [ACM](https://dl.acm.org/doi/full/10.1145/3560821).
  - A reviewed Android study tested on 40 UTA-RLDD videos. See [ENIAC paper](https://sol.sbc.org.br/index.php/eniac/article/download/46908/46665/).
  - I did not extract their findings. Reviews say camera methods need an unoccluded face and good lighting.

### Inferences
- Phone front cameras generally lack IR illumination, so night performance is a likely weakness. This is inference, not sourced. Sahi's IR camera on the Pi is the fix.
- The reaction-test approach fails on user effort and on separating drowsiness from distraction (the Optalert critique). Camera-based phone apps depend on mount position, lighting and heat. These are plausible reasons for low adoption but are not confirmed by sources.

### Gaps
- No Play/App Store ratings, review counts, download figures or complaint text for any drowsiness app.
- No independent accuracy test of any commercial drowsiness app.
- No sourced battery or heat data.
- CarSafe per-event accuracy and power figures.
- No evidence on adoption or discontinuation dates for the named drowsiness apps.

## 4. Lessons for presenting a safety score without making drivers feel judged

### Takeaway
There is little published design research here. The evidence is design choices in shipped products and complaints about them. Everything below is inference from the cited findings.

### Cited Findings (design choices that exist in shipped products)
- CMT separates a two-week "Behavior Score" for feedback from a "Premium Score" for pricing. See [CMT](https://www.cmtelematics.com/drivewell-score/).
- CMT's white paper averages over at least 150 miles so one-off events do not dominate (search summary only; see [white paper](https://www.cmtelematics.com/wp-content/uploads/2025/02/DriveScore-white-paper.pdf)).
- State Farm shows a map with events after each trip, lets drivers reclassify trips, and does not tie its 14-day score directly to price. See [State Farm FAQ](https://www.statefarm.com/customer-care/faqs/drive-safe-save.html).
- CR says hard-braking penalties can discourage evasive braking. See [CR/CFA](https://advocacy.consumerreports.org/research/consumer-reports-and-cfa-letter-calling-on-auto-insurers-to-make-telematics-programs-more-transparent-and-accountable).

### Inferences
- Keep the score descriptive and rolling, not a judgement per event. Avoid pricing or third-party sharing entirely, as Sahi's privacy design already does.
- Let drivers dismiss or reclassify an event, such as passenger use or emergency braking.
- Do not penalize emergency braking. Consider excluding events near a detected hazard or crash.
- Explain each event with a map and time so the score feels explainable, as CMT and State Farm do.
- Sahi's Pi-based drowsiness and phone events are higher-confidence than phone-sensor proxies. Present them separately from motion-based events, with confidence shown.

### Gaps
- No sourced UX research on how scores affect driver motivation or emotion.
- No sourced evidence on streaks and gamification effectiveness in this domain.
