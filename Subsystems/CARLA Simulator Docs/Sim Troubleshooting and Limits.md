---
title: Sim Troubleshooting and Limits
tags:
  - sim
  - carla
  - troubleshooting
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/README.md
  - sim/start.ps1
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/drive.py
  - sim/src/rtdms_sim/bridge.py
---

# Sim Troubleshooting and Limits

Back to [[CARLA Simulator Docs]]. Open project items: [[Open Items and Next Steps]]. Past problems
and their fixes: [[CARLA Simulator Build Record]] §8, §16.

## Troubleshooting

| Symptom | Likely cause | What to do | Source |
|---|---|---|---|
| A venv `.exe` (e.g. `rtdms-sim`) is blocked | Windows App Control | use `python -m rtdms_sim.app` | `sim/README.md:48-49` |
| The window does not open; the app waits | CARLA server not ready | `start.ps1` waits for port 2000, then 10 s; by hand, wait for the server | `sim/start.ps1:69-73` |
| The server stays frozen after a crash of the app | sync mode left on | the next `Sim()` turns it off and clears leftover `hero` / `traffic` cars | `drive.py:89-94`, `world_extras.py:52-70` |
| HUD says DMS offline | no `/alert` answer within 1 s (0.4 s timeout, 10 Hz poll) | check the Pi service and the network; the car never acts on an offline DMS | `bridge.py:73`, `:92-93` |
| Real Pi not reachable over Tailscale | laptop Tailscale in "NoState" | start `C:\Program Files\Tailscale\tailscale-ipn.exe`, then check `tailscale status` | 17 Dec session; see the warning below |
| Two pads, doubled inputs | Steam or DS4Windows adds a virtual pad | close it | `sim/README.md:88-89` |
| Reverse does nothing | an alert is active (not NORMAL) | wait for the alert to clear; the HUD shows `gear R` anyway | `app.py:456` |
| Car will not hand back the wheel | brake alone, a light steer, or eyes judged closed | steer past 0.3 (after the deadzone) for 0.4 s with the eyes open | `reactions.py:61-62`, `:121-136` |
| False drowsy alerts in webcam mode | looking down reads as eyes closed | look at the screen; recalibrate (`c` in the webcam window or `--calibrate`) | `sim/README.md:208`, `:110-114` |
| Constant drowsy / drinking alerts from the real Pi | camera focus or calibration off | open `http://<pi>:8080/` and check eye openness; refocus and press Calibrate | Pi camera page (17 Dec session) |
| No sound | no audio device, mixer failed, or `--no-sound` | the console prints `sound off: …`; the screen still explains | `sound.py:130` |
| First spoken line is late | the phrase is not cached yet | `prepare()` makes them at start; `sim/voice_cache/` keeps them | `sound.py:132-134` |
| No road clips after a crash | CARLA gone before the app closed, or `--no-dashcam` | close the window with Esc or `start.ps1 -Stop`; don't kill CARLA first | `app.py:567-571`, `start.ps1:29-37` |
| Laptop too hot or low fps | Epic quality, full screen, traffic | `start.ps1 -Quality Low -Windowed`, fewer cars | `sim/start.ps1:8` |

> [!warning] Two rows above come from a live session, not from the code or a vault note
> - **Tailscale "NoState":** seen three times on 17 Dec. Starting the Tailscale app fixed it each time
>   without a login.
> - **Real Pi alerts from camera focus:** seen on 17 Dec. The Pi's camera page showed eye openness
>   0.12 with a drowsy and a drinking alert.
>
> Neither is recorded in the vault yet.

## Known limits

| Limit | Source |
|---|---|
| A sim is not a car: use it for the reaction chain and relative changes. A pad steers differently from a wheel, hence the per-driver baseline. | `sim/README.md:202-203` |
| In a real car, steering angle needs the CAN bus (OBD usually does not give it), and lane position needs a road-facing camera. | `sim/README.md:204-205` |
| Fusion's vehicle thresholds are stubs from the scripted driver; calibrate them on volunteer sessions. | `sim/README.md:206-207`, `fusion/src/dms_fusion/__init__.py:107-115` |
| Keep right and the pull-over take the rightmost *driving* lane, which can be an exit lane; the car then follows the exit. | `sim/README.md:209-210` |
| The 60-car `unresponsive_traffic` scenario crashes in CARLA's `world.tick()` (stack overflow) on 16 Dec, with the committed code too. | `sim/README.md:211-212` |
| Eyes shut, then the face lost before the 8 s trigger → no alarm at all (fusion gap). | `fake_pi.py:60-61`, [[Open Items and Next Steps]] |
| The sim does not treat `emergency: "crash"` as an emergency; a crash alert reaches it as `max` → pull-over. | `bridge.py:54` |
| Reverse is ignored during any alert; the HUD still shows `gear R`. | `app.py:456`, `hud.py:70` |
| "Doors unlocked" is shown and spoken in STOPPED, but no code unlocks a door. | `explain.py:132` |
| The Pi's buzzer is not driven; the laptop copies its patterns. | `sound.py:1-9` |
| The phone is not detected from the webcam; F-keys stand in. | `sim/README.md:113-114` |
| No Pi Docker test suite run on this laptop (no Docker). | [[Open Items and Next Steps]] |

> [!question] README out of date in places
> - `sim/README.md:41-46` describes front and rear dash cams whose last 15 s are kept in memory. The
>   working-tree code renders them after the drive from the CARLA recorder ([[Module - replay_clips]]).
> - `sim/README.md:213-214` says the sim has not yet been run with the real Pi, camera, watch or pad.
>   It has run with the real Pi and its camera since 2 Dec ([[CARLA Simulator Build Record]] §16.7).
> - `sim/README.md:148` counts 12 scenarios; there are 13.
> - `sim/README.md:135` says takeover is "past ~38 %". The code needs about 36 % ([[Sim Controls]]).
