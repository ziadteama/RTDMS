# Fleet DMS / AI dashcam vendors: driver-facing apps and in-cab experience

Scope: Motive, Samsara, Netradyne, Lytx, Nauto, Cipia, Seeing Machines. Research done 2026-12-21 with about 19 search/fetch calls. The evidence is thin in places, and each Gaps subsection says where. Most outcome numbers are vendor-reported. No Reddit threads came back in search results, so driver sentiment comes from app-store reviews, Capterra/G2 reviews, a trucking forum and 2021 press on Amazon DSP drivers.

## 1. Which behaviours are detected

### Takeaway
Mature products detect 15–20+ behaviours, split between road-facing (following distance, stop signs, lane departure, speeding) and driver-facing (phone, drowsiness, distraction, seatbelt, smoking). Sahi's three-behaviour scope (drowsiness, distraction, phone) matches the core driver-facing set. Most vendors also bundle road-facing events and driver-facing events into one score.

### Cited Findings
- Motive: AI Dashcam detects "more than 20" safety events including mobile phone use, drowsiness and close following. Fleets choose which behaviours to detect and set speed/duration thresholds for in-cab alerts and video capture. — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/); [Motive AI page](https://gomotive.com/ai/)
- Lytx: in-cab alerts for cell phone use, eating/drinking, smoking, no seatbelt, speeding and inattentiveness. Audio alerts need the DriveCam SF300 or higher. This list comes from a 2020 Heavy Duty Trucking article, so it may be dated. — [Lytx driver-powered features](https://www.lytx.com/blog/lytx-driver-powered-safety-features); [HDT](https://www.truckinginfo.com/news/lytx-adds-driver-powered-approach-to-in-cab-training)
- Samsara: AI detects distraction and mobile usage and sends in-cab alerts. — [Samsara distracted driving FAQ](https://www.samsara.com/ca/guides/fleet-faq/can-ai-dash-cams-detect-distracted-driving-behaviors)
- Netradyne: the Driver•i GreenZone score covers both risky behaviours and positive ones (stop signs, following distance, attentiveness, yielding to pedestrians, speed limits). It also has a "Driver Drowsiness with DMS Sensor" product. — [Netradyne GreenZone](https://netradyne.com/features/greenzone-score)
- Cipia: Fleet Sense issues real-time alerts for drowsiness, distraction and risky actions. The newer FS10 adds fatigue, distraction, phone use and seatbelt checks plus ADAS features such as collision warning. — [SDCExec](https://www.sdcexec.com/software-technology/press-release/21207160/cipia-cipia-releases-fleet-sense-driver-monitoring-device); [Automotive World](https://www.automotiveworld.com/news-releases/cipia-unveils-adas-capabilities-for-cipia-fs10-redefining-its-fleet-safety-offering-with-a-360-road-and-driver-monitoring-solution/)
- Seeing Machines Guardian Gen 3: detects fatigue and distraction. Gen 3 launched at CES 2024 with refined microsleep detection and eye-gaze tracking. In November 2025 an over-the-air "attention sharing" capability was added for commercial trucks and buses. — [HDT CES 2024](https://www.truckinginfo.com/news/seeing-machines-unveils-latest-guardian-technology-at-ces-2024); [Seeing Machines fleet](https://seeingmachines.com/fleet)
- Nauto: the Prevent product covers distracted driving, and "Predictive Risk Fusion" combines in-cab and outward-facing context to alert earlier. — [Nauto Predictive Risk Fusion](https://www.nauto.com/blog/nautos-predictive-risk-fusion-alerts-drivers-to-dangerous-driving-situations-sooner-when-they-are-distracted-giving-them-more-time-to-avoid-collisions)

### Inferences
- Nobody sells a driver-facing-only product. Road context (following distance, cut-ins) is the main source of the false-positive complaints in section 3, so Sahi's choice to avoid road-facing judgments avoids that class of complaint.

### Gaps
- Camera-obstruction and tailgating detail per vendor was not checked.
- Seeing Machines' exact behaviour list was not extracted.

## 2. In-cab alerts: modality, escalation, alert fatigue, sensitivity

### Takeaway
The common pattern is to alert the driver in the cab first and escalate to a manager only if the behaviour persists or is severe. Escalating audio (beeps, then voice) is standard. Seeing Machines adds seat vibration, which corresponds to Sahi's smartwatch haptic. Vendors fight alert fatigue by capping uploads, offering per-behaviour thresholds and having humans or cloud AI filter false events.

### Cited Findings
- Motive: enabling in-cab alerts coaches in real time, and only unresolved behaviour escalates to the manager dashboard. A cloud step scores each event's confidence and low-confidence events go to Motive's safety team for review. — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/); [Motive Driver Safety brief](https://gomotive.com/wp-content/uploads/2026/06/Product-Brief_Driver-Safety.pdf)
- Motive says a 400+ person review team filters false positives. Motive also cites a UK case study with a 67% drop in risky events within 10 days of enabling in-cab alerts (vendor figure). — [Motive on accurate AI](https://gomotive.com/blog/accurate-ai-builds-trust-and-improves-safety/); [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/)
- Samsara: distraction triggers escalating in-cab alerts "from subtle beeps to voice prompts like 'Distracted.'" It also caps uploads per hour or day to limit alert fatigue. Samsara's rollout guide warns that turning on every optional feature, in-cab alerts included, at once can overwhelm drivers and managers, and recommends a phased approach. — [Samsara FAQ](https://www.samsara.com/ca/guides/fleet-faq/can-ai-dash-cams-detect-distracted-driving-behaviors); [Samsara rollout guide](https://www.samsara.com/pdf/Safety+Program+Rollout+Guide.pdf)
- Samsara's newer driver experience page describes an in-cab AI assistant that coaches in real time. Drivers can ask it questions by voice, check in by voice at shift start and get a briefing, and managers can contact the driver through the dash cam. — [Samsara driver experience](https://www.samsara.com/ca/products/workforce-management/driver-experience)
- Seeing Machines Guardian: visible, audible and haptic feedback via a vibration unit under the seat. — [Seeing Machines fleet](https://seeingmachines.com/fleet); [Fleet Maintenance](https://www.fleetmaintenance.com/equipment/chassis-body-and-cab/product/55278545/seeing-machines-guardian-generation-3)
- Nauto: most warnings go to the cab for self-correction, and supervisors are notified only for recklessness or patterns. — [CCJ on Nauto Prevent](https://www.ccjdigital.com/new-in-cab-fleet-technology-monitors-for-distracted-driving/)
- Geotab and Teletrac Navman bundle several fatigue indicators into a single compound event to cut alert counts. — [Geotab release](https://www.geotab.com/press-release/ai-video-telematics-driver-fatigue-coaching/)
- Netradyne argues that false in-cab alerts teach drivers to ignore the next one, which is a vendor claim. — [Netradyne on false positives](https://www.netradyne.com/blog/the-hidden-cost-of-false-positives)
- Immediate feedback evidence: a 2017 peer-reviewed study found in-cab warnings gave a 66% reduction in fatigue events, and 95% when real-time direct feedback was added. This is the strongest non-vendor evidence for in-cab alerts. — [Taylor & Francis abstract](https://informahealthcare.com/doi/abs/10.1080/15389588.2017.1306855) (found via search snippet only, not opened)
- Lytx added detection of distraction patterns in the cab without recording video of the driver, plus a Driver Self-Coaching flow. — [CCJ](https://www.ccjdigital.com/lytx-driver-risk-alerts-video); [SDCExec](https://www.sdcexec.com/transportation/press-release/21200448/lytx-lytx-launches-new-aipowered-features-to-protect-driver-privacy-and-empower-realtime-selfcorrection) (page returned 403 on fetch, so details come from the search summary)

### Inferences
- Sahi's escalation (buzzer, then watch vibration) has no downside against this pattern. The vendor lesson is to cap alert frequency and let users tune thresholds, and to phase features in at onboarding.
- Anything resembling a nagging voice is the most-complained-about element (see section 3).

### Gaps
- Actual alert latency was not published by any vendor in the sources found.
- Netradyne's and Cipia's in-cab sound design was not found.

## 3. Driver app: score, coaching, video review, dispute, recognition

### Takeaway
Netradyne has the most complete driver app: daily/weekly/monthly GreenZone score, goals, fleet average, shared event videos, DriverStars and mobile coaching. Samsara, Motive and Lytx all offer score trends, routed self-coaching and recognition. Dispute processes are manager-mediated and mostly appear in Amazon DSP coverage, not in vendor driver-app descriptions.

### Cited Findings
- Netradyne Driver•i app: shows GreenZone score, goals and fleet average by day, week and month. Drivers can view shared event videos filtered by type, date, severity and recognition, run mobile coaching sessions, comment with managers and mark videos as favourites. Sign-in needs credentials from Netradyne. — [App Store listing](https://apps.apple.com/us/app/driveri/id1392990449)
- GreenZone score updates through the workday from edge processing of all driving time. Managers see an itemised list of how behaviours affect the score. Fellow drivers cannot see each other's scores. — [Netradyne GreenZone](https://netradyne.com/features/greenzone-score); search summary of [Netradyne self-coaching](https://www.netradyne.com/driver-self-coaching)
- Netradyne says a 50-point GreenZone increase equals a 13–15% drop in collision rate. This is the vendor's claim, not independent research. — [Netradyne GreenZone](https://netradyne.com/features/greenzone-score) (as relayed in search summary)
- DriverStars: earned for stopping at stop signs, safe following distance, attentiveness, yielding to pedestrians and obeying speed limits. A customer mentions streak recognition for consecutive stop-sign stops. — [Netradyne GreenZone](https://netradyne.com/features/greenzone-score)
- Samsara Driver App: safety score trends over custom ranges, such as 7 or 30 days. Managers send feedback after a trip or event. Low-severity events route to drivers for self-review and high-risk ones to managers. There is a Safety Leaderboard. — [Samsara driver coaching](https://samsara.com/products/safety/driver-coaching/); [Samsara safety](https://samsara.com/solutions/safety)
- Motive: AI Coach generates personalised feedback and coaching videos reviewed in the Driver App. Training videos are auto-assigned to drivers who repeat behaviours. The Safety Score can feed recognition or bonuses. The AI dashcam automatically identifies positive driving. — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/)
- Motive's Event Validation Engine is described as stopping drivers being penalised for false positives. — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/)
- Lytx Driver App: self-coaching, performance metrics, ELD/DVIR, HOS and safety tips. Eligible low-severity behaviours route to short guided workflows. — [Lytx driver app](https://resources.lytx.com/features/driver-app); [Lytx self-coaching blog](https://www.lytx.com/blog/introducing-self-coaching-giving-drivers-more-ownership-of-safety); [FleetOwner](https://www.fleetowner.com/technology/article/21179593/lytx-offers-self-correcting-tool-for-truck-drivers)
- Nauto Driver app: launched for self-coaching, with drivers seeing their VERA scores and high-risk footage. — [Nauto blog](https://www.nauto.com/blog/now-available-nauto-driver-mobile-application); [CCJ](https://www.ccjdigital.com/business/article/14938209/nauto-develops-new-driver-coaching-dashboard-mobile-app)
- Dispute: Amazon says DSPs can "appeal a safety event" and have it removed from the DSP scorecard, but reporting says appeals take time and the scorecard affects pay. This is Netradyne on Amazon vans, and the 2021 reporting may be dated. — [Vice/Motherboard](https://www.vice.com/en/article/amazons-ai-cameras-are-punishing-drivers-for-mistakes-they-didnt-make/)
- Samsara's driver-experience page does not mention a score, video review, dispute, SOS or privacy for the app, so none of these can be confirmed from that page. — [Samsara driver experience](https://www.samsara.com/ca/products/workforce-management/driver-experience)

### Inferences
- The consistent driver-app skeleton is score trend, a short reviewable list of events with video, a positive-recognition channel, and a low-friction path to contest an event. For a no-manager product like Sahi, "self-coaching on low-severity events" maps directly onto the trip summary, and a "mark as false alert" action would fill the dispute role.
- Netradyne's inclusion of positive behaviours in the score is the clearest answer to the surveillance feel.

### Gaps
- How each score is computed (weights, formulas) is not public beyond Netradyne's "itemised behaviours". Motive's and Samsara's scoring formulas were not found.
- No vendor description of a formal driver-side dispute workflow was found apart from the Amazon coverage.

## 4. Camera pairing, phone connection, driver login

### Takeaway
Fleet cameras do not pair to a driver's personal phone the way Sahi does. They connect via cellular to the cloud, and the driver app logs in with fleet-issued credentials. The only phone-pairing hint is Netradyne's credential-based sign-in.

### Cited Findings
- Netradyne Driver•i app sign-in requires credentials obtained from Netradyne (through the fleet). — [App Store listing](https://apps.apple.com/us/app/driveri/id1392990449)
- Samsara's voice check-in at shift start assigns the vehicle, route and profile. — [Samsara driver experience](https://www.samsara.com/ca/products/workforce-management/driver-experience)
- Motive's collision alerts rely on a vehicle gateway or AI Dashcam Plus sending data to Motive's servers. — [Motive help center](https://helpcenter.gomotive.com/hc/en-us/articles/26104461936797-Unconfirmed-Collision-Alerts)

### Inferences
- A local BLE or Wi-Fi link between camera and phone, with no cloud account, is a differentiator for Sahi.

### Gaps
- Bluetooth/Wi-Fi camera-to-phone pairing details were not found for any vendor, and I did not search for them specifically.
- Biometric/face-based driver identification was not covered.

## 5. Crash detection, SOS, emergency notification

### Takeaway
Motive has the clearest documented crash-to-emergency flow, and it runs through the fleet manager. No driver-self-SOS equivalent was confirmed for the other vendors in these searches.

### Cited Findings
- Motive detects severe collisions from acceleration and z-axis change (e.g. rollover) and says it detects 99% of severe collisions within seconds. A safety team reviews the video to confirm. The fleet manager gets a priority number connecting to local emergency dispatchers via the RapidSOS network. — [FreightWaves](https://www.freightwaves.com/news/motive-unveils-first-responder-alert-service-for-commercial-vehicle-collisions); [Motive blog](https://gomotive.com/blog/anatomy-of-a-crash/)
- Limitation: if the impact is severe enough that the device cannot send data, no unconfirmed collision alert is generated. This is a failure mode to note for Sahi's own design. — [Motive help center](https://helpcenter.gomotive.com/hc/en-us/articles/26104461936797-Unconfirmed-Collision-Alerts)
- Samsara has a blog post titled "next-gen safety: weather intelligence, SOS alerts, AI-powered coaching". I saw only the title, not the content, so I cannot say what the SOS feature does. — [Samsara blog](https://www.samsara.com/blog/next-gen-safety-samsara-weather-intelligence-sos-alerts-ai-powered-coaching)

### Gaps
- Samsara SOS behaviour, and Netradyne, Lytx, Nauto and Cipia crash/SOS flows, were not confirmed.
- No vendor was found notifying a driver's personal contacts, which is Sahi's WhatsApp/SMS flow.

## 6. Privacy, consent, privacy modes, driver and union pushback

### Takeaway
Driver-facing cameras are the main flashpoint. Vendors now offer privacy modes and "detect without recording" options. Legal exposure is mainly Illinois BIPA class actions. Union opposition is strongest in the UPS/Lytx dispute.

### Cited Findings
- Motive has a driver privacy mode that can disable the driver-facing camera for selected drivers. — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/)
- Netradyne says drivers can detect risk without recording inward video or turn the inward camera off entirely (per search summary of the App Store/Netradyne pages, not directly quoted). — [Netradyne self-coaching](https://www.netradyne.com/driver-self-coaching)
- Lytx added distraction/risk alerts that work without recording video. — [CCJ](https://www.ccjdigital.com/lytx-driver-risk-alerts-video)
- Lytx settled a BIPA class action by truck drivers in Illinois for a reported figure above $4 million (sources differ on the exact amount) with no admission of liability. — [Yahoo News](https://www.yahoo.com/news/drivers-settle-class-action-lytx-000902903.html)
- A BIPA suit was filed against Samsara alleging facial scans captured without consent. I saw this only in search results, not the primary filing. — [CDLLife](https://cdllife.com/?p=83980)
- UPS/Lytx: the 2023 UPS–Teamsters contract is reported to say "Vehicles may not be equipped with inward-facing cameras". Critics (a Teamsters dissident group and WSWS, both partisan) argue "sensor" wording lets inward devices stay, and a coalition called Teamsters Against Surveillance wants the cameras removed. Lytx says the devices in package cars do not record audio or video. — [FreightWaves](https://www.freightwaves.com/news/ups-testing-of-telematics-tools-draws-ire-of-union-dissident-group); [TDU](https://www.tdu.org/technology-violations); [Teamsters Against Surveillance](https://actionnetwork.org/petitions/teamsters-against-surveillance)
- Quebec precedent: in 2017 a court upheld a ruling that Sysco Quebec could not install driver-facing cameras after a union complaint. — [CDLLife](https://cdllife.com/?p=83980)
- Amazon's privacy policy for its Netradyne cameras reportedly allows footage to be used in employment decisions (2021). — [CNBC](https://www.cnbc.com/amp/2021/02/03/amazon-using-ai-equipped-cameras-in-delivery-vans.html)
- Drivers on Amazon vans described the system as "paranoia"-inducing in press coverage. — [Yahoo/Vice](https://news.yahoo.com/amazon-drivers-describe-paranoia-working-185048361.html)

### Inferences
- Because Sahi stores nothing in the cloud and the driver owns the unit, the employer-surveillance objection mostly doesn't apply. Biometric consent is still worth documenting, and the "attention classifier without stored face video" approach mirrors where Lytx and Netradyne are moving.

### Gaps
- Current (2026) status of the Samsara BIPA suit was not checked.
- I did not find non-US regulation detail (GDPR, Egypt) in these searches.

## 7. Driver reviews and complaints

### Takeaway
Fleet-camera driver sentiment is polarised. The app-store ratings I found are mixed (Netradyne's is low, Motive's high), and the recurring complaints are false events, constant monitoring, harsh voice alerts and app bugs. There is a conflict in the Netradyne rating between sources.

### Cited Findings
- Netradyne Driver•i iOS: 3.2/5 from 547 ratings at the time of my fetch. A search summary of the same listing reported 1.6/5, so the sources conflict and I did not resolve it. — [App Store](https://apps.apple.com/us/app/driveri/id1392990449)
- Netradyne reviews on the App Store: one calls it "a valuable tool for improving safety, accountability, and driver performance". Others say it gives no useful data or feedback and has bugs (Dec 2024), that alerts are frustrating and sometimes inaccurate and flag speeding "right away" when only slightly over (Jun 2025, "makes you a worse driver"), and that the camera is intrusive and watches the driver rather than traffic (Aug 2024). — [App Store](https://apps.apple.com/us/app/driveri/id1392990449)
- Motive Driver (Android): 4.2 (33,383 reviews) on Grand Screen, 4.52 (27,185) on AppBrain, 4.5 (34.4K) on App Pricing Lab. iOS: 4.40 (11,553 ratings) on Chrome-Stats. Reported pain points are bugs, update-driven connection resets and poor camera/AI performance. One review says the company can use the app against drivers. These are aggregator figures, not verified Play Store data. — [Grand Screen](https://grand-screen.com/apps/motive-driver/reviews/); [AppBrain](https://www.appbrain.com/app/motive-driver/com.keeptruckin.android); [Chrome-Stats](https://chrome-stats.com/d/com.keeptruckin.android)
- Capterra and G2 reviewers on Netradyne and Motive say the systems produce false captures, that so many alerts could bury a genuine drowsiness event, and that false blame creates extra work for office staff. — [Capterra Netradyne](https://www.capterra.com/p/238200/Netradyne/reviews); [G2 Netradyne](https://g2.com/products/netradyne/reviews)
- Amazon drivers on Netradyne: most false positives are stop-sign violations (stopping past the line to see around obstacles, or yield signs read as stops). Drivers report being penalised when a car cuts in. The following-distance event reportedly triggers at 0.6 seconds or less. One driver was flagged as distracted for changing the radio or drinking water, and the computer-generated voice alerts were called "rage-inducing". — [Vice/Motherboard](https://www.vice.com/en/article/amazons-ai-cameras-are-punishing-drivers-for-mistakes-they-didnt-make/); [Carscoops](https://www.carscoops.com/2021/09/amazon-delivery-drivers-say-they-are-being-unfairly-punished-by-ai-cameras/)
- A VTTI study found Lytx had a known issue with false rolling-stop alerts, so it was not evaluated on that task. — [VTTI report (via search)](https://vtechworks.lib.vt.edu/bitstreams/6d4b6449-5654-40df-8351-338184bab4d4/download) (not opened)
- Trucking forum threads about Netradyne cameras exist (e.g. Knight rollout), not summarised here. — [TruckingTruth](https://www.truckingtruth.com/truckers-forum/Topic-34701/Page-2/knight-to-get-ai-netradyne-cameras)

### Inferences
- The stop-sign and cut-in complaints came from road-facing judgments. Sahi's driver-facing-only scope should avoid most of them. The remaining risks are false drowsiness/distraction calls (glances at mirrors, sunglasses) and nagging repetition.

### Gaps
- No Reddit (r/Truckers, r/AmazonDSPDrivers) posts were retrieved. The search engine did not surface them, so these should be read directly.
- Samsara Driver, Lytx Driver and Nauto Driver app-store ratings were not retrieved.
- The 2021 Amazon coverage predates the current product versions.

## 8. Published effectiveness claims and independent evidence

### Takeaway
Nearly every number is a vendor claim. The independent evidence is a VTTI test of alert success rates (commissioned work, with disputed marketing use) and a peer-reviewed fatigue-feedback study.

### Cited Findings
- Motive: claims an 80% estimated accident reduction within a year and 63% lower accident costs, and up to 99% accuracy (vendor). — [Motive driver coaching](https://gomotive.com/products/features/driver-coaching/)
- Motive's VTTI-based claim of 86% alert success is the title of its 2023 press release. Motive's page carries a notice that an arbitrator ruled Motive's statements that benchmark tests show its dash cam is three to four times more successful, accurate and fast than Samsara's to be "literally false" under the Lanham Act. — [Motive press release page](https://gomotive.com/company/news/press-release/study-by-virginia-tech-transportation-institute-reveals-motives-ai-dashcam-successfully-alerts-drivers-to-unsafe-driving-behavior-86-of-the-time-2023-07-25/)
- Samsara: an Eurovia USA case study shows an 80% drop in mobile-use events within 30 days of enabling in-cab alerts, and Samsara cites roughly a 75% crash-rate drop over 30 months (vendor). — [Samsara FAQ](https://www.samsara.com/ca/guides/fleet-faq/can-ai-dash-cams-detect-distracted-driving-behaviors); [Samsara safety](https://www.samsara.com/fleet/solutions-safety)
- Nauto: an internal 2018–2019 study reported 40–47% reductions across distraction measures with in-cab alerts. Nauto says customers see up to 80% collision reduction (vendor). — [Nauto study blog](https://nauto.com/blog/nauto-study-finds-drivers-decreased-distraction-with-help-from-ai)
- Nauto, VTTI: up to 90% in-cab alert success for distracted scenarios, and 87% of alerts delivered before the swerve zone. The test was a simulation with a light-duty vehicle and the release came from Nauto. — [Work Truck Online](https://www.worktruckonline.com/10251043/vtti-study-up-to-100-in-cab-alert-success-rate-for-distracted-drivers)
- Netradyne: 50-point GreenZone gain equals 13–15% fewer collisions (vendor). — [Netradyne GreenZone](https://netradyne.com/features/greenzone-score)
- Amazon claims after Netradyne rollout: accidents down 48%, stop-sign/signal violations down 77%, following distance down 50%, no-seatbelt down 60%, distracted driving down 75%. These are Amazon's own figures and are unverified. — [Carscoops](https://www.carscoops.com/2021/09/amazon-delivery-drivers-say-they-are-being-unfairly-punished-by-ai-cameras/)
- Independent: in-cab warnings gave a 66% fatigue-event reduction, and 95% with direct real-time feedback, per a 2017 peer-reviewed study. — [Taylor & Francis abstract](https://informahealthcare.com/doi/abs/10.1080/15389588.2017.1306855)

### Inferences
- Immediate in-cab feedback is the best-supported lever. Sahi should treat the vendor percentages as marketing and cite the 2017 study if it needs evidence.

### Gaps
- No independent false-positive rate for any vendor's driver-facing detections was found.
- Seeing Machines and Cipia effectiveness figures were not retrieved. Seeing Machines results exist on TT News ("releases safety results") but were not opened.

## 9. Corporate status, acquisitions and discontinuations (as of late 2026)

### Cited Findings
- Nexar and Nauto signed a definitive merger agreement. Nexar's CEO Zach Greenberger would be CEO and Nauto's Stefan Heck would chair the board. The closing was not confirmed in the sources found, so check. — [CCJ](https://www.ccjdigital.com/business/mergers-acquisitions/article/15829461/fleet-safety-tech-merger-nauto-nexar-unite); [Fleet Equipment](https://www.fleetequipmentmag.com/nexar-nauto-merger-physical-ai-platform/)
- Lytx: bought by GTCR in 2016 (about $500M), then a majority stake went to a Permira-backed company in 2020. Current ownership was not confirmed. — [Fortune](https://fortune.com/2016/02/19/trucking-camera-maker-lytx-acquired-for-500-million); [Work Truck Online](https://www.worktruckonline.com/news/lytx-acquired-by-private-equity-firm)
- Seeing Machines distributes Guardian Gen 3 in the Americas via a referral deal with Mitsubishi Electric Automotive America. — [HDT](https://www.truckinginfo.com/news/mitsubishi-electricautomotive-america-inks-deal-with-seeing-machines)

### Gaps
- Nothing found on Cipia, Motive, Samsara or Netradyne corporate changes, and nothing on product discontinuations. The Motive Driver app was formerly KeepTruckin (package `com.keeptruckin.android`).
- Cipia has no dedicated driver-facing mobile app in any source I found. Fleet Sense routes to fleet managers via middleware. Seeing Machines likewise showed no driver or consumer app.
