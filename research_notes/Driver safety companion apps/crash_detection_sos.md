# Crash detection and emergency SOS: smartphone and wearable benchmarks (as of Dec 2026)

Research coverage note: about 25 tool calls. Several primary pages (Life360 support, Life360 blog) returned HTTP 403, so Life360 details come from search-result summaries and are marked as secondary. Nothing below about Garmin Messenger, Egypt availability for Apple or Life360, Android false-negative reports, or WhatsApp-based auto-SOS is established; these are listed under Gaps.

## 1. Detection method, thresholds, minimum speed, device requirements

### Takeaway
No vendor publishes numeric g-force thresholds. Google and Apple describe multi-sensor ML trained on test or real crash data. Life360 is the only one with published gating numbers (25 mph, battery above 10%). The only public numeric thresholds are in patents (about 2–3 g, sustained about 1 s, multi-axis) and are proposals, not validated results.

### Cited Findings
- Pixel: Google's AI sits in Activity Recognition and compares accelerometer, GPS and microphone data with test-crash data, to separate crashes from bumps and swerves. It targets severe crashes, not minor scrapes, and is ambient (runs whenever the user is in a car). — [Google Store: Car Crash Detection](https://store.google.com/us/magazine/car-crash-detection)
- Pixel requirements: SIM, and location, physical-activity and microphone permissions. Location should be "Allow while app is in use". Does not work in Airplane mode, with Battery Saver on, or while roaming. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Pixel device scope: the support page is inconsistent (Pixel 4a and later in one section, Pixel 3 and later in another). — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Apple: covers front, side and rear impact and rollover for passenger cars (sedans, minivans, SUVs, pickups). Apple says it "cannot detect all car crashes". Requires iPhone 14 or later (iOS 16+), Apple Watch Series 8 or later / SE 2 / Ultra (watchOS 9+), and a cellular or Wi-Fi connection. Sensor data is processed on-device and discarded unless the user opts in to share; raw audio is never collected. — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Life360: uses phone accelerometer and GPS. Needs a vehicle moving over 25 mph (reaching it within 5 s before impact), Drive Detection on, battery above 10%, and iOS location set to Always. On Android, motion permissions are needed. Minor crashes under the threshold may go unnoticed, and a call in progress can delay or block detection on some carriers. This is a search-result summary of Life360 pages. — [Life360 support (summary via search)](https://support.life360.com/hc/en-us/articles/23053410919063-Life360-Free-Crash-Detection). A second Life360 page is reported to say 20% battery; I could not verify this.
- Noonlight: uses GPS, accelerometer, gyroscope and magnetometer, with data collected from trip start to end, to tell a crash from a phone dropped or rattling in a cup holder. Thresholds are not published. — [Noonlight help](https://help.noonlight.com/en/articles/2577897-car-crash-or-dropped-phone-here-s-how-noonlight-detects-the-difference)
- Sygic Truck Navigation (Jan 2021): collision detection on the phone, combining several sensors. — [Work Truck Online](https://www.worktruckonline.com/10134831/sygic-introduces-truck-lifeguard-emergency-assistance)
- Samsung phones: a car-crash sensor and a hidden system app ("MoccaMobile") exist on the S24 series and Z Fold 5 (and appear on the S25 Ultra), but the feature is not active in any region. Android Authority found no settings entry or user report. Article dated 30 Dec 2024. — [Android Authority](https://www.androidauthority.com/samsung-galaxy-s25-car-crash-detection-sensor-3511840/)
- Samsung watches: sources describe fall detection and SOS, not car-crash detection. A Croma article claims a Galaxy Watch6 crash feature but it is unconfirmed, and a WTOP column (Aug 2024) says Samsung offers no crash detection. — [WTOP](https://wtop.com/tech/2024/08/column-how-to-enable-crash-detection); [Croma](https://croma.com/unboxed/samsung-smartphones-may-soon-get-iphone-like-crash-detection-feature)
- Patents (proposals, not validated): a dropped phone bounces to about 2 g and 3 g is suggested as a vehicle threshold. Another suggests 2–2.5 g to mark "dropped". Others require the threshold to be sustained about 1 s, exceeded on at least two axes, or use velocity history to rule out walking. — [US10083551B1](https://patents.google.com/patent/US10083551); [USPTO 7119669](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7119669)
- Sensor range: a sensor-maker blog argues low-g accelerometers capped at about 8 g false-trigger on potholes and that reliable crash detection needs sensors measuring hundreds of g. This is vendor opinion. — [ST blog](https://blog.st.com/?p=26698)
- A Virginia Tech paper notes dropped phones cause false positives and the phone is not rigidly coupled to the vehicle. — [Vanderbilt-hosted PDF (WreckWatch)](https://www.dre.vanderbilt.edu/~schmidt/PDF/wreckwatchj.pdf)

### Inferences
- Phones suppress false positives mainly by requiring a driving context (speed or Activity Recognition) before arming. Sahi's pure-accelerometer approach should require "in vehicle" context from GPS speed or the Pi link.
- Sahi has an advantage: the Pi is rigidly mounted in the car, so a Pi-side IMU could corroborate a phone-side impact.

### Gaps
- No published numeric thresholds from Google, Apple or Samsung.
- No peer-reviewed false-positive rate for phone-based detection was found.

## 2. Countdown, alarm, cancel UX, no-response behaviour

### Takeaway
Countdowns range from about 15 s (Garmin) to 60 s (Pixel); Apple uses 10 s of alert plus 30 s of countdown. Everyone sounds a loud alarm plus vibration, and "I'm OK" is the main cancel. Sahi's 30 s sits in the middle, close to Apple's 30 s final countdown and Sygic Truck's 30 s.

### Cited Findings
- Pixel: the phone vibrates, sounds an alarm and asks by voice and on screen. There are 60 s to respond. "Emergency" or the slider calls 911 and notifies contacts; "Cancel" or "I'm OK" stops it. With no response it turns on speakerphone, calls emergency services, says a crash happened and shares approximate location, then repeats. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Pixel Watch interop: if paired, both devices check in and you can respond once on either. — [Google Store](https://store.google.com/us/magazine/car-crash-detection)
- Apple: iPhone sounds an alarm and shows an alert for 10 s. If there is no response, a 30 s countdown follows, with loud whoops, vibration and LED flash on the phone and aggressive taps on the Watch. Then it calls emergency services. — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Apple, earlier wording: MacRumors (Apr 2023) cites a 20 s no-response window. This conflicts with the current page, so the figure changed over time or varies by page. Apple also removed the line telling users to tap Cancel during the timer. — [MacRumors, 5 Apr 2023](https://www.macrumors.com/2023/04/05/crash-detection-support-document-update/)
- Apple call audio: a looped local-language message says a severe crash was detected and the user is unresponsive. It repeats every 5 s, drops in volume after the first playback, and gives coordinates with a search radius. — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Garmin incident detection: a message on the device and paired phone says contacts will be informed after 15 s, and the user can cancel. — [Garmin manual](https://www8.garmin.com/manuals/webhelp/fenix66s6xpro/EN-GB/GUID-8F7F297D-23C5-4256-8939-16A4D04408C1.html)
- Google Android Emergency SOS (manual trigger, 5 power presses): either touch-and-hold for 3 s or an automatic 5 s countdown, with an optional alarm. Video auto-share gives 15 s to cancel. — [Android Help](https://support.google.com/android/answer/9319337?hl=en)
- Sygic Truck Lifeguard: 30 s countdown, then an emergency SMS to one chosen contact, plus a one-tap emergency call with the number pre-filled by country. — [Work Truck Online](https://www.worktruckonline.com/10134831/sygic-introduces-truck-lifeguard-emergency-assistance)
- Noonlight: a four-digit PIN cancels; can trigger with the app closed. — [VentureBeat 2018](https://venturebeat.com/2018/09/27/noonlights-updated-app-calls-emergency-services-when-you-suffer-a-car-crash/)

### Inferences
- A PIN or deliberate action to cancel (Noonlight) reduces accidental cancels but adds friction for a driver in shock. A single large "I'm OK" is the industry norm.
- Phone vendors favour ending in an automatic emergency voice call. Sahi's WhatsApp/SMS to contacts is a different design, because it depends on contacts reading it, and its handling of "no one replies" is not covered by any benchmark found.

### Gaps
- Exact alarm loudness and haptic patterns are not published.

## 3. Who is contacted, message content, location, call vs SMS, Egypt availability

### Takeaway
Pixel and Apple call emergency services directly and also notify contacts. Garmin and Sygic contact only personal contacts (Garmin explicitly does not contact emergency services). Egypt is not on Google's supported-country list. Apple and Life360 Egypt status is unverified.

### Cited Findings
- Pixel contacts: if Emergency Sharing is on, contacts get a text with the user's name, a real-time location link, battery percentage and an optional message. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Pixel supported countries: Australia, Austria, Belgium, Canada, Denmark, France, Germany, India, Ireland, Italy, Japan, Netherlands, Norway, Portugal, Singapore, Spain, Sweden, Switzerland, Taiwan, UK, US. Egypt is not listed. Languages: Danish, Dutch, English, French (and Canada), German, Italian, Japanese, Mandarin, Norwegian, Spanish, Swedish (no Arabic). — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en). Expansion history (Oct 2023, India added): [9to5Google](https://9to5google.com/2023/10/31/google-pixel-car-crash-detection-new-countries/)
- Google Emergency Sharing is a live-location link, ends after 24 h, needs at least one contact, internet and location on, and is available only in certain countries. — [Android Help](https://support.google.com/android/answer/9319337?hl=en)
- Apple: calls emergency services, and emergency contacts get a message with location. Medical ID is offered to responders. Latitude/longitude is included even with Location Services off. Contacts are not notified if Messages is not the selected text app. Only one emergency number is dialled when a region has several, and some responder lines need menu input that cannot be automated. — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Garmin: Garmin Connect sends an automated text and email with the user's name and GPS location to emergency contacts, and the manual states it does not contact emergency services. The paired phone needs a data plan. Incident detection works only for certain outdoor activities and is described as supplemental. — [Garmin manual](https://www8.garmin.com/manuals/webhelp/fenix66s6xpro/EN-GB/GUID-8F7F297D-23C5-4256-8939-16A4D04408C1.html)
- Garmin inReach / Garmin Response: a 24/7 coordination centre receives SOS messages, passes location to rescue agencies and can set up direct messaging with them. Garmin reports users self-rescued over 12% of the time with its help. This is satellite SOS, a different product from Connect incident detection. — [Garmin 2025 inReach SOS review](https://www.garmin.com/en-US/blog/?p=36421)
- Life360: crash alerts go to the Circle and emergency contacts and are included in paid tiers. Emergency Dispatch is an option on Gold and Platinum. This comes from a search-result summary of Life360 pages. — [Life360 plans](https://www.life360.com/en-gb/plans-pricing)
- Noonlight: sends profile data (including medical information) and location to first responders, who check in by text and call. It is paid (about $9.99/month per one review), US-only (50 states, no international). Its help center said Android crash response was "soon", and the date is unknown. — [Noonlight help](https://help.noonlight.com/en/articles/2442094-how-does-automatic-crash-response-work); [SafeWise review](https://www.safewise.com/personal-safety/noonlight/)
- bSafe: on alarm, all guardians are notified with live location. The primary guardian gets a call and the others get texts. Premium adds live audio/video streaming. — [bSafe FAQ](https://www.getbsafe.com/help)
- Sygic consumer navigation app: no crash alert to contacts or services found. It offers a post-crash dashcam video save (Premium+). — [Sygic dashcam](https://sygic.com/what-is/dashcam)

### Inferences
- Because Pixel and Apple crash detection are not available in Egypt (Pixel confirmed, Apple unverified), a third-party app addresses a real gap, and Arabic language support is a differentiator.
- Egypt's 123 is an ambulance number and I did not verify its auto-dial behaviour. A tap-to-call fallback on the SOS screen matches Sygic's pre-filled-number pattern.
- Combining a live-location link (Google's pattern) with one-shot coordinates in the SMS would give the best low-connectivity result.

### Gaps
- Apple Crash Detection availability in Egypt, and Life360 Crash Detection availability in Egypt, were not checked.
- Garmin Messenger's role in incident alerts was not found.
- Samsung SOS (Galaxy Watch fall/SOS messaging) specifics were not fetched from Samsung.

## 4. False-positive and false-negative problems and mitigation

### Takeaway
Apple's iPhone 14 launch produced the best-documented false-positive wave (skiing, roller coasters). Apple's mitigation was software tuning plus guidance, and the effect was never publicly quantified. Life360 says it filters amusement parks and ski resorts. No false-negative statistics were found anywhere.

### Cited Findings
- Reported triggers: skiing/snowboarding, roller coasters, snowmobiles, dancing at a music festival. — [MacRumors, skiers 30 Nov 2022](https://www.macrumors.com/2022/11/30/crash-detection-triggered-by-skiers/); [Hackaday, 12 Oct 2022](https://hackaday.com/2022/10/12/rollercoasters-are-triggering-the-iphones-crash-detection-system); [Tom's Guide](https://www.tomsguide.com/news/iphone-crash-detection-set-off-by-dancing-at-a-music-festival)
- Summit County, Colorado: 185 crash-notification calls between 13 and 22 Jan 2023, against roughly half that volume on a busy past winter day. A director warned the calls "desensitize dispatchers and divert limited resources". — [MacRumors, 3 Feb 2023](https://www.macrumors.com/2023/02/03/apple-responds-to-false-crash-detection-report/); [MacRumors, 5 Apr 2023](https://www.macrumors.com/2023/04/05/crash-detection-support-document-update/)
- Apple response: optimizations in iOS 16.1.2 and watchOS 9.2 (late 2022). Whether this reduced false calls is unclear. Apple staff visited the dispatch center. — [MacRumors, 3 Feb 2023](https://www.macrumors.com/2023/02/03/apple-responds-to-false-crash-detection-report/)
- Apple UX change (April 2023): the support text now says "don't hang up" if the call connects, and the line telling users to tap Cancel was removed. Heavy ski clothing can hide a call being placed. — [MacRumors, 5 Apr 2023](https://www.macrumors.com/2023/04/05/crash-detection-support-document-update/)
- Pixel acknowledges high-impact activities can trigger detection, and it may not detect all crashes. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Life360: says false positives usually come from sudden stops or jarring movements, that it filters amusement-park and ski-resort events, and that it prompts the user after an event to report a false alarm. This is from search summaries of Life360 pages, so treat it as secondary. — [Life360 blog](https://www.life360.com/blog/crash-detection); [Life360 False Collision Alerts](https://support.life360.com/hc/en-us/articles/23053549450391-False-Collision-Alerts)
- A third-party complaint page attributes Life360 false alerts to GPS drift and sudden stops. — [Sikayetvar](https://www.sikayetvar.com/en/life360-us/life360-sends-false-crashleaveplace-alerts-how-can-i-stop-them-q-20934)

### Inferences
- The Apple episode shows the cost is borne by dispatchers, not the user. Sahi sends to personal contacts rather than a PSAP, so the harm is lower, but repeated false WhatsApp/SMS messages will train contacts to ignore it, and the 30 s countdown plus "False alarm" needs to be well designed.
- Useful mitigations to copy: a context gate on speed, a deceleration profile plus a post-impact "stationary" check, and a post-event "was this a false alarm?" feedback prompt (Life360).
- A phone crash alert corroborated by a Pi-side signal (driver unresponsive, impact) could cut false positives.

### Gaps
- No false-negative statistics. Only vendor disclaimers that not all crashes are detected.
- No independent test of Pixel false-positive rates was found.

## 5. Background reliability on Android

### Takeaway
Android OEM battery managers (Xiaomi, Oppo/Realme, Samsung among the worst per DontKillMyApp) can kill background services, and a foreground service alone is often insufficient. Vendors cope with explicit user guidance. The user's realme GT 6T belongs to the Realme/Oppo ColorOS family.

### Cited Findings
- DontKillMyApp documents aggressive OEM restrictions. Xiaomi and Samsung consistently rank among the worst. — [Android Police](https://www.androidpolice.com/2019/01/13/dontkillmyapp-com-shames-oems-that-needlessly-kill-useful-background-processes-to-save-battery-life/); [DontKillMyApp on F-Droid](https://f-droid.org/en/packages/com.urbandroid.dontkillmyapp/)
- Developer reports say Oppo and Vivo run periodic cleanup sweeps that can kill background processes regardless of foreground service status, and Oppo/Realme need startup in background, no battery optimization and auto-launch enabled. These are developer blogs, not the DontKillMyApp site. — [DEV Community](https://dev.to/stoyan_minchev/what-android-oems-do-to-background-apps-and-the-11-layers-i-built-to-survive-it-28bb); [Mintlify OEM restrictions](https://www.mintlify.com/ivangonzalezg/react-native-background-guardian/concepts/oem-restrictions)
- Life360 tells Android users to disable battery optimization for the app, as it is a common reason crash detection fails. — [Life360 blog (search summary)](https://www.life360.com/blog/crash-detection)
- Pixel and Google Emergency SOS stop working with Battery Saver on, in Airplane mode, or while roaming (Pixel CCD). — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- Apple and Life360 both state conditions (iOS "Always" location, battery above 10%, no power saving). — [Apple Support 104959](https://support.apple.com/en-us/104959); Life360 support (above)

### Inferences
- Sahi should surface an in-app "detection health" check (battery optimization exempt, OEM autostart, Always-on location, Battery Saver off) and warn when it is not met. Google and Life360 both fail silently in these states.
- Pairing with the always-powered Pi mitigates phone battery issues, if the Pi can raise the alert independently.

### Gaps
- No quantified kill rates per OEM; no Realme-specific, current (late-2026) settings paths verified.

## 6. Permissions, onboarding, consent, privacy

### Takeaway
Pixel and Apple do on-device processing and opt-in sharing. Life360 has a documented privacy controversy (location data sale, 2021) which is relevant to trust.

### Cited Findings
- Pixel setup: Personal Safety app > Features > Car Crash Detection > Set up. It needs location, physical-activity and microphone permissions. — [Google Store](https://store.google.com/us/magazine/car-crash-detection)
- Apple: on-device processing, sensor data discarded unless opted in, raw audio never stored. It can be turned off in Settings > Emergency SOS ("Call After Severe Crash"). — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Garmin: emergency contacts must be added in Garmin Connect before incident detection can be enabled. — [Garmin manual](https://www8.garmin.com/manuals/webhelp/fenix66s6xpro/EN-GB/GUID-8F7F297D-23C5-4256-8939-16A4D04408C1.html)
- Google Emergency Sharing is unavailable for supervised users under the age of consent. — [Android Help](https://support.google.com/android/answer/9319337?hl=en)
- Life360: The Markup (Dec 2021) reported it sold precise location data of millions of users; the privacy policy shares driving event data with Arity for insurance pricing; a 2024 breach exposed data of over 400,000 users. These come from a search summary; the 2021 report is primary. — [The Markup](https://themarkup.org/privacy/2021/12/06/the-popular-family-safety-app-life360-is-selling-precise-location-data-on-its-tens-of-millions-of-user)

### Inferences
- A contacts-first onboarding (require at least one verified contact, a test message) matches Garmin's gate and avoids a silent SOS that goes nowhere.
- Sahi's local-only privacy stance is a differentiator against Life360's trust problems, and the relay (WhatsApp) should be disclosed in consent.

### Gaps
- Egypt-specific consent or telecom regulation of automated messages was not researched.

## 7. Life360 specifics

### Takeaway
Life360 offers crash detection across paid tiers with optional Emergency Dispatch on Gold and Platinum; its main user-facing problems are surveillance concerns, data sales and some battery impact. Sources conflict on exact tiers and prices, and Life360's own pages returned 403 so this is secondary.

### Cited Findings
- Tiers (search summary of Life360 plan pages): crash detection in all paid tiers; Emergency Dispatch option on Gold and Platinum; individual driver reports on Gold and Platinum on one page (another page differs). One page gives Silver $7.99, Gold $14.99, Platinum $24.99 per month; another gives Silver $5.49, Gold $12.99, Platinum $24.99. — [Life360 plans](https://www.life360.com/en-gb/plans-pricing); [Life360 free vs paid](https://www.life360.com/?p=481673)
- "Crash Detection for All" blog and a "Free Crash Detection" support article exist, suggesting a free tier of crash alerts, while a 2026 Life360 blog also mentions upgrading to Gold. The exact free-tier scope is unresolved. — [Life360 blog](https://www.life360.com/blog/safety-for-all-introducing-crash-detection-for-all-life360-members); [Life360 support](https://support.life360.com/hc/en-us/articles/23053410919063-Life360-Free-Crash-Detection)
- Teen-surveillance criticism; teens share ways to defeat it; Life360's COO said most teens are fine with location sharing. — [Yahoo UK](https://uk.news.yahoo.com/life360-popular-family-tracking-app-102001718.html)
- Battery: a third-party review says Life360 may reduce daily battery by around 10%; user ratings for crash detection precision were 4/5 in one hands-on test. — [FamiSafe review](https://famisafe.wondershare.com/app-review/life360-review.html), a competitor's site, so treat with caution.
- Insurer data sharing: a news report of a driver whose "free" app fed his insurer. — [Yahoo News](https://www.yahoo.com/news/feels-violation-atlanta-driver-free-190400466.html)

### Gaps
- Dated launch history of Life360 crash detection and of the free tier.
- Google Play review analysis (no aggregate complaint data found).
- Life360 in Egypt: not checked.

## 8. Accessibility and low-connectivity behaviour

### Takeaway
Most vendors require connectivity. Pixel and Apple need a SIM or cellular/Wi-Fi, and Noonlight needs cellular data. SMS fallback exists in Garmin (text and email) and Sygic (SMS). Accessibility details are thin.

### Cited Findings
- Pixel needs a SIM, and does not work in Airplane mode. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en). It may be unable to call on a weak network or during another call (same page).
- Apple needs a cellular or Wi-Fi connection; Apple Watch Ultra 3 can use satellite where available. — [Apple Support 104959](https://support.apple.com/en-us/104959)
- Garmin: the paired phone needs a data plan and coverage; the fēnix 8 Pro can send incident alerts without the phone with an inReach plan. — [Garmin manual](https://www8.garmin.com/manuals/webhelp/fenix66s6xpro/EN-GB/GUID-8F7F297D-23C5-4256-8939-16A4D04408C1.html)
- Pixel uses voice commands ("Emergency", "Cancel") alongside touch, which helps eyes-free or hands-free use. — [Google Pixel Help](https://support.google.com/pixelphone/answer/7055029?hl=en)
- bSafe SOS can be triggered by voice or touch with the phone in a pocket. — [bSafe FAQ](https://www.getbsafe.com/help)
- Noonlight requires cellular data and does not work internationally. — [SafeWise](https://www.safewise.com/personal-safety/noonlight/)

### Inferences
- Sahi's link-free SMS is a sound low-connectivity design (no data needed). Sending SMS first and WhatsApp via the relay second would give the best chance of delivery. The phone is the only one in this set with a separate device (the Pi) that could trigger SOS when the phone is silent.
- A voice "I'm OK" input, as in Pixel, suits drivers who cannot touch the screen after a crash.

### Gaps
- No documented screen-reader or hearing-impairment behaviour for any vendor.
- No data on how WhatsApp-based SOS performs on poor networks.

## 9. WhatsApp-based SOS approaches

### Takeaway
I found no evidence of a mainstream crash or SOS app that sends WhatsApp messages automatically; the official WhatsApp Business API cannot send unsolicited messages without templates. The ecosystem uses SMS, calls and app-specific links. This is a gap and Sahi's relay (unofficial Baileys, ban risk accepted per team CLAUDE.md) appears to be unusual.

### Cited Findings
- Search found Google's built-in Emergency SOS and Emergency Sharing, SMS-based third-party apps and a MacroDroid automation, but no WhatsApp automation. — [Android Help](https://support.google.com/android/answer/9319337?hl=en); [Yahoo Tech](https://tech.yahoo.com/phones/articles/emergency-button-texts-location-android-123015611.html)
- One iOS app listing (Sosify) says an SMS or WhatsApp message suffices for contacts. This is a single listing with no Android detail. — [App Store](https://apps.apple.com/us/app/sosify/id6761686605)

### Gaps
- Not researched: WhatsApp policy on automated messaging, Baileys account-ban reports, delivery of WhatsApp location links in Egypt. These should get a separate check.
