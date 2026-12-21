# Value / enthusiast dashcam companion apps (70mai, VIOFO, Vantrue, DDPai, Xiaomi) — profiles for Sahi

Research date: 2026-12-21. Method note: ~25 web searches/fetches. Reddit was not reachable through the tools (searches returned DashCamTalk instead); Google Play pages returned 404/unavailable, so Play ratings come from a third-party aggregator. 70mai's official connection-guide PDF was too large to fetch; its content is known only through a search-engine summary. Treat items marked "(search summary)" accordingly.

## 1. Connection / pairing UX (Wi-Fi hotspot, BLE, 5 GHz, mobile data, Android "no internet")

### Takeaway
The category norm is a camera-hosted Wi-Fi hotspot with no internet; the phone must leave mobile data/home Wi-Fi to join it. Every vendor has a documented workaround for the Android "no internet / switch network" prompt, which is the main source of pairing pain. DDPai is the only one of the five documenting a BLE handshake (BLE pairing first, Wi-Fi for heavy data). VIOFO's app is Wi-Fi-only, 5 GHz capable.

### Cited Findings
**70mai**
- Official guide (search summary): camera Wi-Fi is a LAN with no internet, so the phone's "No Internet" warning is expected and harmless; Android users who get a "network is poor" prompt should keep the connection rather than switch to their own network; turn off Auto-Join for the camera's Wi-Fi if CarPlay/Android Auto grabs Wi-Fi; check local-network and location permissions; turn off VPN; hotspot LED should be solid green; user must press the camera button to authorize within a time limit; keep phone within ~5 m; min Android 4.4/iOS 9; Huawei phones may fail to auto-connect — [70mai Connection Guide](https://70mai.store/cdn/shop/files/70mai_Dash_Cam_App_Connection_Guide.pdf) (as summarised by search; PDF not read directly)
- Steps vary by model; M300 guide has the user return to the app after joining the hotspot to finish authorization (same source, search summary).
- DashCamTalk thread: a user could not get any phone to join the M310 hotspot; suggested fix was resetting camera by pressing its button five times; unresolved/unconfirmed — [DashCamTalk M310](https://dashcamtalk.com/forum/threads/help-needed-phone-refuses-to-connect-to-my-70mai-m310.52304/)
- App Store description says the app works over Wi-Fi and does not use the SIM card — [70mai iOS listing](https://apps.apple.com/us/app/-/id1337469766)
- Changelog for 3.15.0 reportedly lists "fixed intermittent connection failure" (search summary; APKMirror) — [APKMirror 70mai](https://www.apkmirror.com/?p=11716221)

**VIOFO**
- Wi-Fi only. Enable via Wi-Fi button (hold 3 s); SSID pattern `5G_VIOFO_<model>_xxxx` for 5 GHz models; app may prompt user to switch to the 5 GHz network; home screen lists previously connected devices and tapping one auto-detects/joins its Wi-Fi — [VIOFO blog, Dec 3 2025](https://www.viofo.com/blogs/viofo-car-dash-camera-guide-faq-and-news/get-to-know-the-new-viofo-app-smart-control-for-your-dash-cam)
- Official support: camera Wi-Fi has no internet, so "Connected without Internet" is normal — do not choose "Disconnect." Android fixes: turn on the VPN toggle inside the VIOFO app (keeps traffic bound to camera network), turn off third-party VPN/antivirus, pick "Stay Connected"/"No thanks" on the WLAN-assistant prompt, or disable "Stay connected" setting. iOS black live view fixed by blocking the app's cellular data. Diagnostic: browse to `http://192.168.1.254` while on camera Wi-Fi to confirm camera is serving files — [VIOFO Support](https://support.viofo.com/support/solutions/articles/19000127932-how-to-use-viofo-app-)
- Permissions the new app asks for (iOS): Location, Photos, Bluetooth, Local Network, Wireless Data — [VIOFO blog](https://www.viofo.com/blogs/viofo-car-dash-camera-guide-faq-and-news/get-to-know-the-new-viofo-app-smart-control-for-your-dash-cam). The A229 Pro manual lists Bluetooth only for an optional remote accessory (search summary), so Bluetooth is not the app link.
- Two Play listings coexist: legacy `com.viofo.viofo` (v3.2.23, 10 Apr 2026) and new `com.viofo.dashcam` (v2.0.02, 6 Feb 2026); a moderator said the new one will replace the old — [DashCamTalk VIOFO App Updates](https://dashcamtalk.com/forum/threads/viofo-app-updates.49258/post-665395)

**Vantrue**
- Wi-Fi turns on automatically for 10 min after power-up and shuts off after 10 min idle; re-enable via shortcut keys, voice command or menu; add device → Nexus series → N4 Pro → confirm Wi-Fi SSID; default password 12345678 (reset-to-defaults restores it) — [N4 Pro manual (manuals.plus mirror)](https://manuals.plus/vantrue/n4-pro-3-channel-voice-controlled-smart-dash-cam-manual.pdf), [Vantrue N4 Pro manual](https://cdn.vantruecam.com/files/manuals/Vantrue%20N4%20pro%20User%20Manual%20English.pdf) (via search summary)
- An App Store reviewer said the phone would not find the camera and Wi-Fi could not be switched on (search summary of review); Android Auto reported to interfere (search summary).
- The iOS app named "Vantrue" (id6444843753) is only a GPS-route viewer, rating 4.3 from 215 ratings, developer states no data collected (unverified by Apple) — [App Store](https://apps.apple.com/us/app/ellipal/id6444843753?l=zh&ls=1). The full-control "Vantrue Cam" app was not separately inspected.

**DDPai**
- Only vendor here documenting BLE+Wi-Fi: first-use BLE pairing — power on, app → Device → "+ Add a device" → pick `DDP1C…` from list ("Rescan" if missing) → **press the camera's function button to authorize** (indicator flashes blue). One phone at a time; to switch, turn off BT on old phone / remove device / reset camera. Wi-Fi is then needed for album, settings, preview: iPhone needs manual join (default password 1234567890); Android usually auto-joins, fallback is "Device without Screen" → "Connect to Wi-Fi" — [DDPAI N5 (2026) manual](https://www.ddpai.com/manuals/n5-2026-user-manual)
- Troubleshooting: keep phone within 3 m for BLE; restart phone Bluetooth; "already linked to another phone"; some models (e.g. Mini5) require manual Wi-Fi; **a car's CarPlay/Bluetooth can block the connection** — temporarily switch vehicle Bluetooth off, connect, re-enable — [DDPAI link help](https://cdn.static.ddpai.com/appweb/faq/linkHelp-v2/android/en/index.html)
- N5 Dual spec: "5.8 GHz Wi-Fi 6" with "Wi-Fi Turbo" — [DDPAI N5 Dual](https://www.ddpai.com/dash-cams/n5-dual/)

**Xiaomi / Mi Dashcam**
- Install Mi Home (named "Xiaomi Home" in Europe), turn on the dashcam hotspot, name/password shown on device, connect from within the app; min Android 4.0/iOS 8 (search summary) — [Mi support KA-06847](https://www.mi.com/my/support/article/KA-06847)
- Troubleshooting is generic (power on, hotspot on, restart phone, reset camera, delete saved Wi-Fi entry, try another phone); no Android-specific guidance — [Mi FAQ KA-06351](https://www.mi.com/uk/support/faq/details/KA-06351)
- No evidence found of 70mai devices being integrated in Mi Home (70mai uses its own app, though 70mai is a Xiaomi-ecosystem company—this link was not verified).

### Inferences
- A BLE "wake + authorize" handshake with a physical button press (DDPai, 70mai button-authorization) is the recognised pattern to prove physical possession; Sahi's BLE-first design with HTTP/Wi-Fi fallback already matches the best of these.
- Wi-Fi-only designs force users into the "no internet" Android prompt. Sahi's goal (Wi-Fi only for video, BLE for everything else) avoids the most-cited complaint class. Vendors' workarounds (VPN toggle in-app to bind the process to the camera network) show Android's default network switching must be handled explicitly (e.g. `ConnectivityManager.bindProcessToNetwork` / `WifiNetworkSpecifier`) — this is an engineering inference, not from the sources.
- Car head-unit CarPlay/Android Auto contention is acknowledged by 70mai, VIOFO (via BlackboxMyCar), and DDPai: a recurring in-car-specific failure that Sahi should test.

### Gaps
- 70mai guide PDF not read directly; exact timeout for the authorization press unknown.
- No source on BLE use in 70mai/Vantrue/VIOFO apps beyond permission lists.
- Reddit r/Dashcam threads not retrievable.

## 2. Core features, subscription/cloud, live view, clips, parking, storage

### Takeaway
All five apps are free, local-first remote controls: live view, SD-card browse/download/share, settings, firmware update. Cloud is optional and tied to 4G add-on hardware (70mai, DDPai); none require subscription in the sources found.

### Cited Findings
- **VIOFO (new app):** live view with split-screen/camera switch/mic toggle/landscape; gallery with red-dot dates and file categories; multi-file download; delete/share; local album; remote settings (resolution, WDR/HDR, parking, loop time, G-sensor); GPS route shown during playback; OTA firmware preloaded over Wi-Fi; no cloud or map tab mentioned — [VIOFO blog](https://www.viofo.com/blogs/viofo-car-dash-camera-guide-faq-and-news/get-to-know-the-new-viofo-app-smart-control-for-your-dash-cam)
- **70mai app:** live preview, historical footage, downloads, firmware check; Cloud Album, push notifications, geofence and route filtering, vehicle location, battery monitoring (T800 with 4G hardwire kit), 4K image watermark — [70mai iOS](https://apps.apple.com/us/app/-/id1337469766). Free, no subscription (aggregator) — [Grand Screen](https://grand-screen.com/apps/70mai/reviews/). Omni: route-tracking map synced after each trip; with 4G hardwire kit, remote livestream of interior/exterior and instant collision/suspicious-event alerts; parking features require hardwire kit — [70mai Omni](https://www.70mai.com/omni/)
- **DDPai:** timeline with colour-coded emergency/parking clips; local album usable without camera; auto-download of snapshots/emergency files; "SR overlay" for driving data, crop & share; GPS real-time track and **driving-score history (requires login)**; with 4G Cloud Box + SIM: remote monitoring, geofence entry/exit notifications, cloud storage of key files, collision alerts; driving data cloud sync is opt-in ("Allow to save the driving data") — [DDPAI N5 manual](https://www.ddpai.com/manuals/n5-2026-user-manual); two-way voice via camera speaker/mic and geofencing — [DDPAI N5 Dual](https://www.ddpai.com/dash-cams/n5-dual/)
- **Vantrue:** route map from GPS in Vantrue app/player; four parking modes needing hardwire; high parking power draw reported — [Notebookcheck N4 Pro S](https://www.notebookcheck.net/Vantrue-N4-Pro-S-Review-Clear-coverage-with-a-rear-camera-that-gets-up-close-and-personal.1168373.0.html) and [DashCamTalk N4 Pro](https://dashcamtalk.com/vantrue-n4-pro/) (via search summaries). Cloud: DashCamTalk lists N5 "No", N4 Pro S "Yes" (conflicting/unclear).
- **Xiaomi:** app is the general Mi Home smart-home app (hotspot link); no dashcam-specific feature detail found.

### Inferences
- Trip route map synced after each drive (70mai) and a login-gated driving-score history (DDPai) are the closest analogues to Sahi's Trips + safety score; none combine score with driver-state data.
- Hardwire-kit gating for parking events means "incident clips" in these apps are mostly collision/G-sensor clips, comparable to Sahi's incident clips.

### Gaps
- No storage capacity/eMMC data verified for Omni.
- Xiaomi dashcam app feature set not found in detail.

## 3. Alerts: ADAS / fatigue / DMS and delivery

### Takeaway
Real driver-state monitoring (camera on the face) is nearly absent from these brands' mainstream apps. What is marketed as "driver fatigue warning" is mostly a timer reminder (DDPai: after 4 h of continuous driving). Alerts are voiced by the camera speaker, not pushed to the phone. Vantrue sells a separate IR-camera DMS product.

### Cited Findings
- **DDPai N5 (2026):** "Driver fatigue alert: After four consecutive hours of driving, it prompts you to rest," toggled by the ADAS switch; front-vehicle-start voice alert says "Front vehicle started"; sensitivity High/Med/Low; ADAS needs install-position calibration — [DDPAI manual](https://www.ddpai.com/manuals/n5-2026-user-manual). N5 Dual 2026 spec lists "Driver Fatigue Warning" — [DDPAI N5 Dual 2026](https://www.ddpai.com/my/dash-cams/n5-dual-2026/) (search summary). The DDPai product page for N5 Dual itself does not mention ADAS/DMS — [DDPAI N5 Dual](https://www.ddpai.com/dash-cams/n5-dual/).
- **70mai 4K Omni:** a Neowin review (via search summary) lists "Driver fatigue warning" with front-car-start and emergency detection; lane-departure only works above ~55 km/h (35 mph) with false positives; basic 70mai Omni page lists only lane departure, front car, pedestrian alerts, voice alerts can be disabled, fatigue not mentioned — [Neowin](https://www.neowin.net/reviews/70mai-4k-omni-dash-cam-review-great-image-quality-with-tons-of-advanced-features/) (direct fetch 403; search summary), [70mai Omni](https://www.70mai.com/omni/). One review says ADAS is annoying and most owners turn it off (original Omni; search summary).
- **70mai A810S:** one roundup claimed a built-in "AI Driver Monitoring System"; my follow-up search found no A810S source corroborating any driver-facing camera — treat as unverified/likely marketing error — [Gadgetflow A810S review](https://thegadgetflow.com/blog/70mai-dash-cam-4k-a810s-review-an-all-round-upgrade-built-on-real-driver-feedback/) (no DMS mention in search summary).
- **Vantrue:** N4 Pro / N4 Pro S have a built-in cabin camera with 4 IR LEDs that auto-switches to black-and-white in low light — recording only, no DMS alerts found — [N4 Pro manual](https://cdn.vantruecam.com/files/manuals/Vantrue%20N4%20pro%20User%20Manual%20English.pdf) (search summary). Separate **Vantrue S1 Pro DMS** page: STARVIS 2 IMX662 sensor, 4 IR LEDs, DMS on/off toggle, black-and-white IR when active; and a standalone "DMS Driver Monitoring Camera with IR Detection" (VT-F020016, $99.99) on Newegg claimed to detect fatigue/distraction/phone/smoking; compatibility unverified — [Vantrue S1 Pro DMS](https://www.vantrue.com/products/s1-pro-dms) (search snippet; direct fetch hit 429), [Newegg](https://www.newegg.com/p/0PD-0072-000C5) (search snippet; 403).
- **VIOFO:** no driver-facing fatigue feature found. **Xiaomi:** none found.
- Accuracy: no independent lab test of any consumer fatigue feature found; roundups are affiliate content (e.g. claims DMS works above ~15 mph) — [roundup list via search](https://misec.net/best-ai-powered-dashcams/).

### Inferences
- Sahi's face-based drowsiness/phone detection plus smartwatch haptics is differentiated versus the timer-style "fatigue" reminders of 70mai/DDPai; the only comparable products are Vantrue's S1 Pro DMS/VT-F020016 (speaker alerts presumably; delivery not verified).
- ADAS alert annoyance reports suggest alert-fatigue risk; per-alert toggles and sensitivity (DDPai High/Med/Low) are the standard mitigation.

### Gaps
- How Vantrue DMS delivers alerts, and whether the app surfaces DMS events: not found (fetch rate-limited).
- 4K Omni's driver-fatigue mechanism (timer vs camera) not confirmed; the 4K Omni has no driver-facing camera in anything I found.

## 4. Trip score, GPS track, SOS/emergency

### Takeaway
GPS route/trip history exists in 70mai, DDPai, Vantrue and VIOFO (playback-only); only DDPai documents a driving score. No SOS/crash-notification-to-contacts feature found in any of the five; 4G kits give remote alerts to the owner, not emergency services.

### Cited Findings
- DDPai app shows real-time track/location plus "driving score history" (login required) — [DDPAI manual](https://www.ddpai.com/manuals/n5-2026-user-manual)
- 70mai: post-trip route map; GPS coordinates for locating the car in an emergency; 4G kit pushes collision/suspicious-event alerts — [70mai Omni](https://www.70mai.com/omni/)
- VIOFO: GPS route during playback only; one Android user reported GPS data missing from downloaded files while iOS shows the path — [DashCamTalk](https://dashcamtalk.com/forum/threads/viofo-app-updates.49258/post-665395)
- Vantrue: route map on GPS; reviewers found built-in GPS unreliable (search summary).
- No SOS/call-for-help feature found in any official listing reviewed.

### Inferences
- Sahi's crash-detect + WhatsApp/SMS SOS is not matched in this segment (in the sources found).

### Gaps
- DDPai scoring formula unknown; Xiaomi none.

## 5. Privacy and permissions

### Takeaway
Disclosures vary: 70mai's iOS listing declares the broadest collection (contact, precise location, user content, identifiers, usage, ads data); DDPai declares crash diagnostics only; Vantrue's GPS viewer declares none. Cloud features are opt-in via 4G hardware.

### Cited Findings
- 70mai iOS: data "not linked to you" includes contact info, precise/coarse location, user content (photos/videos, audio, support messages), search history, identifiers, usage/ad data, diagnostics; purposes include third-party advertising and developer marketing (self-declared, unverified by Apple) — [70mai iOS](https://apps.apple.com/us/app/-/id1337469766)
- DDPai iOS: only crash diagnostics declared — [DDPai iOS](https://apps.apple.com/us/app/ddpai/id1139717657)
- Vantrue iOS GPS viewer: no data collected; may use location in background — [App Store](https://apps.apple.com/us/app/ellipal/id6444843753?l=zh&ls=1)
- VIOFO: permissions Location, Photos, Bluetooth, Local Network, Wireless Data — [VIOFO blog](https://www.viofo.com/blogs/viofo-car-dash-camera-guide-faq-and-news/get-to-know-the-new-viofo-app-smart-control-for-your-dash-cam)
- Android location permission is needed to read/join Wi-Fi SSID; 70mai guide asks for location + local network (search summary).
- Chinese-server concerns: I found no sourced reporting on this for these specific apps.

### Gaps
- Google Play Data Safety sections not retrievable; China-server claims unverified.

## 6. Ratings and recurring complaints / good UX patterns

### Takeaway
Ratings are mediocre across the board; the dominant complaint category is connectivity/stability, then update regressions. Good-pattern praise: easy OTA firmware, free, auto-reconnect list.

### Cited Findings
- 70mai: iOS 2.6/5 from 625 ratings (v4.6.0, Nov 27); recent reviews cite connectivity problems and buggy playback — [70mai iOS](https://apps.apple.com/us/app/-/id1337469766). Google Play 3.3/5 from 837 reviews, 226k+ downloads (aggregator, page dated Oct 2025): praise = free, easy firmware updates; complaints = clunky UI, hard-to-find advanced features, crashes, Wi-Fi not staying connected, Android (S23 Ultra) unable to update Omni firmware, no simultaneous front/rear view — [Grand Screen](https://grand-screen.com/apps/70mai/reviews/)
- VIOFO (forum, Android new app): 2K/4K playback audio-only black picture in 3.2.21 (fixed later); slower downloads vs old app; disconnect after ~3.5–4 min; no way to remove device from list; OTA failing on Android 16 — [DashCamTalk VIOFO App Updates](https://dashcamtalk.com/forum/threads/viofo-app-updates.49258/post-665395). iOS reviews cite A229 Pro crashes when downloading (search summary).
- DDPai iOS 3.4/5 from only 18 ratings (v8.2.17); reviewers report live view loss after updates, crashes on newer iPhones, connect/login problems; workaround = forget DDPai Wi-Fi and rejoin — [DDPai iOS](https://apps.apple.com/us/app/ddpai/id1139717657) and review search summary.
- Vantrue: app "occasionally hard to navigate and glitchy"; RCG tester noted connecting the app changed the camera time zone — [DashCamTalk N4 Pro](https://dashcamtalk.com/vantrue-n4-pro/) (search summary).
- Android screen-corruption thread for 70mai fixed by v4.0.1 per a user (search summary) — [DashCamTalk](https://dashcamtalk.com/forum/threads/70mai-android-app-screen-corruption.60499/post-668559)

### Inferences
- Patterns to copy: known-device list with one-tap reconnect (VIOFO), explicit physical-button authorization (DDPai/70mai), background auto-download of emergency clips (DDPai), per-feature toggles + sensitivity, OTA with preloading.
- Patterns to avoid: forced manual OS Wi-Fi joins, silent regressions across updates, no way to forget a device.

### Gaps
- No r/Dashcam data; Play Store ratings for VIOFO, DDPai, Vantrue not obtained; Xiaomi Mi Home ratings not collected.

## Discontinued / date notes
- No discontinuation found for any app. VIOFO is migrating from `com.viofo.viofo` to `com.viofo.dashcam` (2026) — [DashCamTalk](https://dashcamtalk.com/forum/threads/viofo-app-updates.49258/post-665395). DDPai N5 Dual has a 2026 edition; "N5 Pro" does not appear to exist. 70mai app 4.6.0 added A810 Lite 2 support (Nov 27) — [70mai iOS](https://apps.apple.com/us/app/-/id1337469766).
