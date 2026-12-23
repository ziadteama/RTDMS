# Running a full demo

## 1. The app alone (no unit, nothing real is sent)

1. Install the app. On first launch: **I agree**, allow every permission, then **Try demo mode instead**
   and **Finish**. On an installed app: Settings, Diagnostics, **Demo replay mode**.
2. Turn the phone's media volume up.
3. On **Drive**, tap **Demo drive** and pick one state at a time:

| Pick | What to show |
|---|---|
| Normal | the calm car, speed |
| Looking away, Phone call, Texting, Drowsy | the panel color, the car's face, the voice and vibration |
| Strongest alarm | the red panel and the repeated alarm |
| Driver not responding (SOS) | siren, flashing light, "Are you OK?", 45 s countdown. Say or tap **I'm OK** |
| Crash (SOS) | the same, then **Send now**: the app says that nothing was sent |

4. Pick **Normal**, then **Whole demo drive**. When the panel is calm and the car stands still, open
   **Trips**: replay a drive, then open the crash under Incidents for its video and timeline.

The siren uses the full alarm volume, also in silent mode. For a quiet room: Settings, Emergency,
**Crash alarm** off.

## 2. With the unit

1. Turn demo mode **off** and connect: Settings, **Connect a different unit**.
2. Calibrate from Drive with the driver seated as they drive.
3. **Before any SOS test:** without demo mode the messages and the call are real. Use a teammate as the
   only contact, and set Settings, Emergency, **Call after the messages** to **No call** or
   **First contact**. With no contacts saved, the app calls the emergency number.
4. WhatsApp also needs the relay (`relay/README.md`). SMS works without it.

## 3. Build the phone app on Windows

Needs JDK 17 and the Android SDK with NDK 27.1. Copy `app/` to a short path such as `C:\sb\app` first
(long paths break the native build), then:

```powershell
npm ci
npx expo prebuild --platform android --no-install
cd android
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat :app:assembleRelease -I ..\scripts\windows-short-paths.gradle -PreactNativeArchitectures=arm64-v8a
```

The APK is in `android\app\build\outputs\apk\release`. It carries its own code, so it needs no
computer beside it. It is signed with the debug key: uninstall an EAS-built Sahi first, which also
deletes its trips and contacts.
