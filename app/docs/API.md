# Pi API, as Sahi uses it

Base URL: `http://10.42.0.1:8080` (the unit's own hotspot), configurable in Diagnostics (and pairing fallback).
Plain HTTP + JSON. Every route needs `Authorization: Bearer <owner secret>` from pairing (contract 1.8); the link is not encrypted (SAH-59). The app prefers Bluetooth: state arrives as notifications, with a 1 Hz read as the fallback. Types live in
[`src/pi/types.ts`](../src/pi/types.ts); parsers in [`src/pi/parse.ts`](../src/pi/parse.ts) turn
anything malformed into `null`, never a guess.

| Method | Path | On the Pi today | In `mock-pi/` | In demo mode | App uses it for |
|---|---|---|---|---|---|
| GET | `/stream.mjpg` | ✅ `stream.py` | ✅ placeholder frames | — | Setup and calibration (never on Drive tab while driving) |
| GET | `/status` | ✅ `stream.py` | ✅ | ✅ | Drive tab, trips, crash extras (Bluetooth notify; 1 Hz fallback) |
| POST | `/calibrate` | ✅ `stream.py` | ✅ | ✅ | Guided calibration / driving position |
| GET | `/alert` | 🆕 proposed | ✅ | ✅ | Color, notification, voice, haptics (Bluetooth notify; 1 Hz fallback) |
| GET | `/physio` | 🆕 proposed | ✅ | ✅ | Diagnostics (1 Hz) |
| GET / PUT | `/settings` | 🆕 proposed | ✅ | ✅ | Diagnostics → Detection / Thresholds |
| POST | `/test_alert` | 🆕 proposed | ✅ | ✅ | Settings → Alerts → Test alert |
| GET | `/health` | 🆕 proposed | ✅ | ✅ | Diagnostics (1 Hz while visible) |
| POST | `/incident` | 🆕 proposed | ✅ | ✅ | Crash / SOS: keep the ring buffer |
| GET | `/incidents` | 🆕 proposed | ✅ | ✅ | Trips → Incident clips |
| GET | `/incidents/<id>/clip.mp4` | 🆕 proposed | ✅ sample clip | bundled clip | Incident player + download |
| GET | `/incidents/<id>/data.jsonl` | 🆕 **added by the app** | ✅ | ✅ | not read since the clip player redesign |
| GET | `/incidents/<id>/meta.json` | 🆕 proposed | ✅ | — | (not read by the app yet) |
| POST | `/system/restart`, `/system/shutdown` | 🆕 proposed | ✅ (logged, ignored) | ✅ | Diagnostics → Controls |

A 404 from a proposed endpoint means "this Pi runs an older `stream.py`": the app hides that
feature (e.g. no Heart group, a "this Pi does not report fusion alerts yet" banner) and retries
every 30 s. It never fills the gap with its own logic.

## `GET /status` (exists)

Exactly what `models/distraction/scripts/stream.py` `pipeline_loop` builds. Keys under
`drowsiness` come from `scripts/drowsiness.py` `Drowsiness.feed`, keys under `hybrid` from
`scripts/hybrid.py` `Hybrid.feed` (minus `onsets` and `ms`). Optional keys depend on flags.

Before the first frame (`Shared.status` initial value, no `temp_c`):

```json
{"fps": 0, "face": false, "baseline": 0, "levels": {}, "ms": {}}
```

`stream.py --drowsiness --hybrid --no-detect` (the v2 setup the mock imitates):

```json
{
  "fps": 14.3, "face": true, "baseline": 1, "levels": {},
  "ms": {"capture": 1.2, "facemesh": 18.9, "drowsiness": 6.1, "v2_phone": 22.4},
  "temp_c": 64.2,
  "drowsiness": {
    "state": "drowsy", "reasons": ["perclos high"], "perclos": 0.312, "perclos_valid": true,
    "blink_rate": 9.5, "closure_ms": 2400, "openness": 0.31, "face": true,
    "calibrated": true, "message": "calibrated", "ms": 6.1
  },
  "hybrid": {"face": true, "call": false, "texting": true, "action": "texting", "p": 0.91, "ear": 0.03, "lap": 0.84}
}
```

Without `--no-detect`, `levels` holds the release box rules (`{"phone_right_ear": "alert", "drinking": "none"}`).

> [!warning] Two names that mislead
> - `hybrid.ear` is the **phone-at-ear** probability, not the eye aspect ratio.
> - `stream.py` does not expose the eye aspect ratio at all. The app shows `drowsiness.openness`
>   (the face subsystem's calibrated, smoothed eye openness) as "Eye openness".

`drowsiness.state` values: `starting` (before the first report), and `dms_face` `DriverState`
`unavailable | alert | distracted | warning | drowsy`. An unknown value parses as `unavailable`.

## `POST /calibrate` (exists)

No body. Response `{"ok": true}`. The pipeline thread then runs 10 s eyes open + 3 s eyes closed;
the result appears in `/status` → `drowsiness.message`: `"calibrating"` → `"calibrated"` or
`"calibration failed: <reason>"`. The app's calibration screen times the two steps and reads that
message; nothing else is needed.

## `GET /alert` (Pi-link v1.3)

The latest `fusion/src/dms_fusion` `decide()` result:

```json
{"pattern": "repeated", "reasons": ["face drowsy"], "t": 1732117202.4}
```

`pattern` ∈ `none | short_beep | repeated | continuous | max` (`AlertPattern`, fusion's order).
`t` is UTC epoch seconds; use it when `t_src` is `"phone"`, otherwise use arrival time.
Optional `emergency: "unresponsive"` starts the cancellable SOS countdown once per episode. **This is the only input to the phone's alert output** (notification,
voice, haptics, warning panel). See [DESIGN.md](DESIGN.md) for the color mapping.

## `GET /physio` (Pi-link v1.3)

The source of truth is `contracts/pi-link/schemas/physio.schema.json` and its fixture.

```json
{
  "watch_connected": true,
  "hr_bpm": 71,
  "worn": true,
  "quality": "good",
  "hr_baseline_bpm": 74,
  "hr_delta_bpm": -3,
  "hr_trend_bpm_per_10min": -0.8,
  "rr_ms": [845, 850],
  "hrv_state": "valid",
  "rmssd_ms": 35.1,
  "t": 1795189202.4,
  "t_src": "phone"
}
```

Heart rate is not a fatigue signal. `quality` describes the heart-rate stream; PRV/RR and
baseline/delta/trend are Diagnostics-only metrics. Trip heart-rate storage defaults on and can
be turned off in Settings → Privacy. Deleting a trip removes its heart-rate samples too.
The phone writes its clock on connect and every 60 seconds while Bluetooth is connected.

## `GET /settings`, `PUT /settings` (proposed)

```json
{
  "profile": "default",
  "profiles": ["default", "driver-2"],
  "sensitivity": "normal",
  "eye_closure_s": 2.0,
  "offroad_gaze_s": 2.0,
  "phone_s": 1.0,
  "detectors": {"drowsiness": true, "distraction": true, "phone": true, "physiology": true}
}
```

`PUT` takes any subset (`detectors` merges key by key) and answers with the full object. These are
**Pi-side** settings: fusion (and the models' on/off switches) use them. The app only edits them;
it does not apply them. `profile` selects the drowsiness calibration profile (`--face-profile`,
`profiles/` on the Pi).

App-only settings (language, theme, units, voice volume, vibration, crash detection, emergency
contacts) stay on the phone.

## `POST /test_alert` (proposed)

Body `{"pattern": "max"}`. The Pi sounds that buzzer pattern and reports it on `/alert` for ~3 s
(`reasons: ["test alert"]`), so one tap exercises buzzer + `/alert` + the phone's alert engine.
400 for an unknown pattern.

## `GET /health` (proposed)

```json
{
  "cpu_pct": 61.2, "temp_c": 66.1, "throttled": 0, "volts_5v": 5.08, "fps": 14.6,
  "uptime_s": 3725, "mem_used_mb": 2140, "mem_total_mb": 8064,
  "disk_free_mb": 41210, "disk_total_mb": 58940, "camera": "ok",
  "models": {"face": "running", "distraction": "running", "physiology": "running", "fusion": "running"}
}
```

`throttled` is the raw `vcgencmd get_throttled` bitmask; the app decodes bits 0–3 (now) and 16–19
(since boot). `volts_5v` from `vcgencmd pmic_read_adc EXT5V_V`. `models.*` ∈ `running | off | error`.
Polled once a second only while the hidden Diagnostics screen is on screen.

## `POST /incident` (proposed)

Body, sent by the phone the moment it detects a crash (or on manual SOS):

```json
{"t_crash": 1732117202400, "g_peak": 6.4, "lat": 31.20012, "lon": 29.91871}
```

`t_crash` is the phone's wall clock in **ms**; the Pi maps it onto its ring buffer (20 s kept
because this request arrives late over Wi-Fi). Response `{"id": "2026-11-20T15-40-02-400Z"}`.
The Pi writes `incidents/<id>/clip.avi` at once, then `clip.mp4` (ffmpeg, low priority),
`data.jsonl`, `meta.json`.

## `GET /incidents` (proposed)

```json
[{"id": "2026-11-20T15-40-02-400Z", "t_crash": 1732117202400, "g_peak": 6.4, "lat": 31.2, "lon": 29.92, "duration_s": 25, "clip_ready": true}]
```

`clip_ready` stays `false` until `clip.mp4` exists.

## `GET /incidents/<id>/clip.mp4` (proposed)

The app sends `Authorization: Bearer <owner secret>` on the list and the clip, resumes with
`Range: bytes=<have>-` and `If-Range: <etag>` (pi-link 1.8), and asks port 8081 first.
`size_bytes` and `expires_at_ms` in the list are read when present.

H.264 MP4 (phones cannot play MJPEG AVI), 25 s: 15 s before + 10 s after `t_crash`. The app
streams it in `expo-video` and can save it under the app's documents folder.

## `GET /incidents/<id>/data.jsonl` (added by the app)

Not in the spec's table, needed to draw the sensor timeline under the clip. One line per buffered
frame (10 fps), the same `/status` object the ring buffer stored, plus the `/alert` at that moment:

```json
{"t": 1732117187400, "status": { "...": "a /status object" }, "alert": {"pattern": "repeated", "reasons": ["face drowsy"], "t": 1732117187.4}}
```

## `POST /system/restart`, `POST /system/shutdown` (proposed)

No body, `{"ok": true}`. Restart = the monitoring service (systemd unit), not the whole Pi.
The app asks for a native confirmation first.

## Pairing QR code

A standard Wi-Fi QR with extra fields, so any phone camera can still join the hotspot
(`contracts/pi-link/CONTRACT.md` §Pairing is authoritative):

```
WIFI:T:WPA;S:<ssid>;P:<password>;U:http://10.42.0.1:8080;B:<ble name>;K:<setup code>;V:1;;
```

The app needs `K` (16-character setup code, also typed as `XXXX-XXXX-XXXX-XXXX`); it derives the
hotspot password from it. Parser: `parseUnitLabel` in `src/pi/pairing-code.ts`. A paired unit
requires `Authorization: Bearer <owner secret>` on every HTTP request, the stream included.
On Android the app joins with `WifiNetworkSpecifier` and binds its process to that network
(`sahi-native` `joinWifi`), because the hotspot has no internet and Android would otherwise send
requests for `10.42.0.1` over mobile data.
