# What must pass before a Sahi release

What *has* passed, with dates and environments: [EVIDENCE.md](EVIDENCE.md).

## 1. Gates (every change)

| Gate | Command | Pass |
|---|---|---|
| Types | `npx tsc --noEmit` | no output, exit 0 |
| Lint | `npx eslint .` | 0 problems (includes the React Compiler rules: pure render, no state set in effects) |
| Tests | `npm test` | all suites pass; the real-recording replay suite **ran** (not skipped) when `.data/` exists |
| Expo doctor | `npx expo-doctor` (`NODE_USE_ENV_PROXY=1` behind a proxy) | all checks pass |
| Android build | `npx expo prebuild -p android && cd android && ./gradlew assembleDebug` | `BUILD SUCCESSFUL`, APK produced |
| No hardcoded styles in screens | `grep -rnE "#[0-9a-fA-F]{3,8}\b\|fontSize\|fontWeight" src --include=*.tsx \| grep -v src/theme/` | only the comment in `text.tsx` |
| No thresholds on model scores | `grep -rnE "perclos\|openness\|blink_rate\|\.p\b" src --include=*.ts* \| grep -v test \| grep -E "[<>]=?"` | hits only in `pi/parse.ts` (input validation) and `demo/scenario.ts` (generates mock data); none decides an alert |
| No network beyond the Pi | `grep -rnE "fetch\(\|https://" src --include=*.ts*` | only `pi/transport.ts` (the Pi), relay registration, and the incident screen's "Open in Maps" (the driver's tap hands it to the Maps app) |
| Audience check | Every screen touched passes the audience test (`.cursor/rules/end-user-product.mdc`) | PR confirms: driver-facing screens contain no engineering/admin controls; CPU/throttle/memory/disk, per-model switches, numeric thresholds, address entry, demo mode, restart/shutdown, raw EAR/PERCLOS/HR/RR moved to Diagnostics |

Read the output, not the exit code (Agent Guide §4).

## 2. Unit and replay tests (`npm test`)

| Suite | Covers |
|---|---|
| `src/crash/arm-state.test.ts` | pure `armState` logic: armed on enabled + fresh GPS/motion + speed > 20 km/h; disarm reasons (`disabled`, `no_gps`, `no_motion`, `too_slow`); precedence and staleness boundaries |
| `src/services/incident-queue.test.ts` | pure incident queue: retries with exponential backoff (2 s to 60 s cap), deduplication by `client_id`, persistence round-trip surviving restart, success removes entry and records receipt |
| `src/crash/detector.test.ts` | spike + stop → event; spike, no speed drop → none; below 20 km/h → none; < 4 g → none; stop too late → none; stop that does not hold → none; waits for GPS; null speed never arms; optional checks; streaming wrapper fires once; native batch unpacking |
| same, *replay: hardening cases* | dropped phone while stationary (no prior speed) → none; dropped phone while driving then picked up and moved → none (no stillness); speed bump at 30 km/h (3.5–4.5 g spike then continued motion) → none; roller-coaster repeated spikes with sustained motion → none; real-crash positive still passes; missing GPS with IMU stillness → none (requires speed gating & confirmation) |
| same, *replay: normal driving* | 20 min synthetic city drive (bumps to 2.5 g, hard braking, stops at lights) → no event; same drive + injected 5, 6, 7, 8 g impact → detected at the impact |
| same, *replay: real recorded driving* | driverBehaviorDataset trips 16, 17, 20, 21 (~51 min, mounted phone, aggressive braking / turns) under the worst case (always armed, stop after every candidate) → no event; trip 16 + injected 5–8 g → detected |
| `src/pi/parse.test.ts` | `/status` exactly as `stream.py` serves it (initial, v1 levels, v2 drowsiness + hybrid) round-trips; garbage → null; bad fields dropped, never invented; every second of the mock scenario round-trips; `/alert`, `/physio`, `/health` (throttle bits), `/settings`, `/incidents`; pairing QR and typed address |
| `src/pi/alert.test.ts` | every `AlertPattern` mapped, in fusion order; output never gets quieter as severity rises; escalation; driver-state labels per scenario phase and for v1 levels; voice line per state |
| `src/trips/score.test.ts` | safety score examples, monotonicity, short-trip floor; weekly trend |
| `src/utils/format.test.ts` | duration labels |
| `src/services/phone.test.ts` | E.164 phone normalization, Egypt local prefixes (010, 011, 012, 015) to +20, validation |
| `src/services/sos-message.test.ts` | GSM-7 charset assertion, length <= 160 for worst-case coordinates/time, 5 decimals, no URL, crash and manual variants with/without location |
| `src/services/relay/client.test.ts` | relay client against fake fetch: Bearer and X-Install-Id headers, registration timeout, 429 rate limit handling, bad JSON / schema invalid -> null |
| `sos-controller.test.ts`, `SosEngineTest.kt` | composer, demo, cancellation race, deadline recovery, part evidence, retries and cleanup |
| `src/state/secure-install-id.test.ts` | the unit's Pi token stays in the Keystore and is wiped on reset |

## 3. Device checks (a phone, a dev build or release build)

Run on a **mid-range Android** (e.g. Snapdragon 6-series / Helio G85 class, 4–6 GB RAM),
release build (`npx expo run:android --variant release`), not Expo Go, not the debugger.

| # | Check | How | Pass |
|---|---|---|---|
| D1 | Frame rate on Drive while polling | Developer options → *Profile HWUI rendering* (bars) or `adb shell dumpsys gfxinfo edu.aast.rtdms.sahi framestats`, 60 s on Drive with the mock unit running | ≤ 5 % janky frames; no bar above the 16 ms line during state changes |
| D2 | Re-renders per poll | `scripts/render-count.mjs` (web) or React DevTools profiler (dev build) with `npm run mock -- --freeze 92` | metric groups render 0× while values do not change |
| D3 | Reduce motion | Settings → App → Accessibility → *Remove animations* | no press scale, no `max` pulse; color changes and progress bars remain |
| D4 | Driving lock | demo mode, wait for the scenario speed > 10 km/h | only state, speed, hold-to-SOS visible; unlocks below 7 km/h |
| D5 | Diagnostics access | Settings → About → tap version 7 times | Diagnostics opens with "for the Sahi team" banner; displays unit status, CPU/throttle/memory/disk, per-model switches, numeric thresholds, address entry, demo mode, relay override, restart/shutdown, raw sensor metrics; not accessible in main tabs or standard Settings |
| D6 | Pairing | scan the unit QR (or a test QR `WIFI:T:WPA;S:test;P:pw;U:http://<laptop>:8080;;`) | system "connect to device" prompt, then Drive shows data; mobile data still works |
| D7 | Unit offline / reconnect | stop the mock, wait 2 s, start it again | banner within ~1 s of the 3rd failed poll; recovers without a tap |
| D8 | Alerts with the screen off | mock running, lock the phone | notification + voice + vibration on each escalation |
| D9 | Background crash detection | demo mode, lock the phone, wait 2 min, unlock: "Monitoring this trip" notification present; `adb logcat` shows motion batches | the foreground service survived |
| D10 | SOS end to end | Run TC-SOS-RESUME below on a test SIM. Separately simulate a demo crash | Real mode shows carrier evidence per contact. Demo never sends |
| D11 | Calibration | mock unit, Settings → Your Sahi unit → Set up driving position | 10 s / 3 s steps, voice says "close your eyes", "Calibrated" at the end |
| D12 | Delete all data | Settings → Privacy and my data → Delete all data | app restarts at consent; trips, contacts gone |

## 4. Manual crash tests still to do (cannot be automated)

| # | Test | Setup | Pass |
|---|---|---|---|
| M1 | **Drop test** | demo mode (speed faked by the scenario: wait until it shows > 20 km/h), phone in a padded box, drop from ~1 m onto a cushion | countdown appears within ~6 s of the drop (impact + speed "0" from GPS is not faked in demo: use the *Simulate a crash* path to check the countdown, and the drop to check the 4 g spike in `adb logcat`) |
| M2 | **False alarms, speed bumps** | phone in a dash mount, ≥ 30 min of city driving over bumps | 0 countdowns |
| M3 | **False alarms, hard braking** | empty road, 50 → 0 km/h hard stops ×10 | 0 countdowns (braking stays far below 4 g; the stop alone never triggers) |
| M4 | **Loose phone** | phone on the seat, hard braking | may spike: documented limit, the spec requires a mount |
| M5 | **Real Pi endpoints** | once `phone/incident-buffer` exists: crash in demo → clip appears in Trips → plays, downloads | 25 s clip, timeline aligned with 0 s at the impact |

## 5. Pi side (`phone/incident-buffer`, not built yet)

Ring-buffer and endpoint cost must be measured **with all models running on the Pi**, with
`vcgencmd get_throttled` checked before and after (`.cursor/rules/pi-performance-pipeline.mdc`).

## TC-SOS-RESUME — SAH-7 / AC-SOS-2/4/5 (five kills passed on Android 10; rest pending)

### Device run, 2026-12-23, Huawei FRL-L22, Android 10, one contact

`run-as … kill -9` is refused on this phone, so the process was ended with `am crash`. Android restarted it by itself within about 1 s to 4 s; nobody reopened the app. This is not the same as a process that stays dead until the alarm.

| Killed after commit | New process | UUID, deadline | Submissions | Submitted after the deadline |
|---|---|---|---|---|
| 0.05 s | yes | unchanged | 1 | 0.17 s |
| 2.0 s | yes | unchanged | 1 | 0.18 s |
| 4.5 s | yes | unchanged | 1 | 0.17 s |
| 7.4 s | yes | unchanged | 1 | 1.74 s |
| 8.7 s | yes | unchanged | 1, plus the designed repeat at +61 s (no delivery report yet) | 3.47 s |

The owner confirmed that the messages arrived. They said "Location unknown": Location was off on the phone, and the engine asks only GPS with no fallback (fix in progress). A kill close to the deadline delays the message by the restart time.

Still pending: cancel then kill, Doze, alarms denied, reboot, force-stop, the no-permission cases, two contacts, and Android 16.

### Procedure

Use a debuggable independent Android APK with JS bundled or Metro connected, a test SIM and one consenting test phone. Park the vehicle. Disable demo and automatic calling. Grant SMS, notifications and Alarms & reminders. Confirm the test phone can receive SMS. Do not use an emergency service number. This test sends real SMS.

Run from Bash with one device connected. The script waits for each native commit before timing the kill. Hold manual SOS once per prompt. The offsets target 0%, 25%, 50%, 75% and just before the 10 s deadline. Log transport and shell startup add latency. Check the actual kill time against the logged wall deadline and repeat any missed slot.

```bash
pkg=edu.aast.rtdms.sahi
adb shell run-as "$pkg" id || exit 1
for offset in 0 2.5 5 7.5 9.7; do
  adb shell am start -W -n "$pkg/.MainActivity" >/dev/null
  read -r -p "Ready for offset $offset seconds? Press Enter, then hold SOS. "
  adb logcat -T 1 -v raw -m 1 -e '^stored uuid=' -s SahiSosTest:D '*:S' || break
  adb shell "pid=\$(pidof -s $pkg); sleep $offset; date +%s%3N; run-as $pkg kill -9 \$pid" || break
  sleep 12
  adb shell am start -W -n "$pkg/.MainActivity" >/dev/null
  sleep 3
  adb logcat -d -v epoch -s SahiSosTest:D '*:S'
  read -r -p "Inspect both phones and wait for reports or retry before Enter. "
done
```

Expect one UUID and unchanged deadline per run, a replacement process and one `submit index=0 attempt=1` near the original deadline without reopening. Check the receiving phone and the incident outcome. An attempt log alone proves neither sent nor delivered. A missing delivery report after confirmed SENT permits one attempt 2 near +60 s. With prompt positive reports there must be no second attempt. Verify a missing sent result after kill stays UNKNOWN with no automatic repeat.

- Repeat at 2.5 s with immediate relaunch after kill. Expect the same countdown with about 7 s or less remaining. Tap I'm OK, kill again with `adb shell "run-as $pkg kill -9 \$(pidof -s $pkg)"` and wait past expiry. Expect cancelled and zero submissions. Repeat while tapping cancel at zero. Only one transition may win.
- Repeat with `adb shell dumpsys deviceidle force-idle` and restore with `adb shell dumpsys deviceidle unforce`. Deny Alarms & reminders in Android settings before a separate run. Expect the warning and potentially delayed inexact wake. After an SOS journal has been written by this build, restart during the countdown and leave the device locked. Check recovery against the original deadline before first unlock, then unlock and verify that the same incident appears. Repeat after upgrading with a legacy journal and verify migration on the first unlocked access.
- Verify that the first touch on “I’m OK” cancels as soon as the countdown appears and that closing the result returns to a usable screen, including after a notification launch with no back stack. Verify Send now without a fix with a process kill after approval and before the normal alarms update. The earlier wake should recover the approved five-second wait.
- Separately use `adb shell am force-stop "$pkg"` during countdown. Relaunch after expiry within 30 minutes for immediate recovery. Repeat after 31 minutes for the decision prompt and no silent submission. Test both choices.
- Repeat with SEND_SMS denied, no contacts, demo, and a crash or unresponsive test input. Check failed, nobody messaged, no real dispatch, and the configured countdown with siren, strobe and phone voice cancellation respectively. Watch ACK must never cancel.
