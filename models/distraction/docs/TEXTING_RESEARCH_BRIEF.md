# RTDMS — Texting Detection: Project Brief

Written 2026-12-20 for an outside researcher who has never seen this project. You do not have the
repository. Ask for any file named here and the team will paste it.

This brief gives you **facts and constraints only**. It does not suggest a method, a model, a
dataset or a data strategy. Choosing those is your job.

---

## 1. The project

**RTDMS (Real-Time Driver Monitoring System)** is a final-year B.Sc. computer-engineering project
in Egypt, aimed at fleets, logistics, public transport and car makers. It watches the driver and
warns them when they are drowsy or distracted.

| Behaviour | Status |
|---|---|
| Drowsiness (eye closure, blinks) | live |
| Looking away / head down for more than 2 s | live (face model) |
| Phone call (phone at the ear) | live |
| Drinking / eating | live, being validated |
| **Texting** | **not working: this is your task** |
| Heart rate and wear quality from a smartwatch | live |
| Driving behaviour (lane, steering) | live in a driving simulator |

Pipeline shape:

```
IR camera (one reader) ──► face landmarks ──► face model (eyes, gaze, head pose)
                       └──► distraction model (call, drinking/eating)
watch ─────────────────► physiology
vehicle / simulator ───► driving signals
all of them ───────────► fusion ──► alert (buzzer, watch vibration, phone app, SOS)
```

---

## 2. Rules every part of the system follows

1. Models **report** results and a quality flag. **Fusion decides** the alert.
2. Bad input (no face, face at the edge of the frame, camera lost) gives `null` / unavailable,
   **never a guess**, and never crashes the pipeline.
3. Training tools (PyTorch and similar) stay **off the Pi**. The Pi runs exported models only.
   Today that is NCNN (INT8); ONNX Runtime is also possible.
4. **Privacy first:** everything runs on the Pi. No cloud. No stored biometric data.
5. A speed or memory claim counts only if it was **measured on the Pi with every model running at
   the same time**.

---

## 3. Fixed constraints

Do not propose changing any of these.

| Constraint | Detail |
|---|---|
| Camera type | **Infrared (NoIR), not RGB.** 160° wide-angle, 5 MP. Every frame is **grey**, day and night. No colour information exists |
| Camera position | **Rear-view mirror**, looking back and down at the driver. Left-hand-drive car |
| Compute | **Raspberry Pi 5, 8 GB**, 4× Cortex-A76 @ 2.4 GHz, Debian 13 arm64, Python 3.13. **CPU only**: the Hailo AI HAT+ is planned but not fitted, so treat it as absent |
| Shared load | The same Pi runs the face model, the call and drinking checks, fusion, a Bluetooth link to the phone app and the watch, an HTTP status server and a video stream |
| Face model | Must keep running at **15 fps or more** while your texting part runs |
| Recordings | **No recordings of the team, volunteers or anyone else, for now.** No phase of your plan may need one. Any check on the Pi may measure speed, CPU, memory and temperature only, and must not store frames or video |
| Training machine | Windows laptop with an NVIDIA RTX 4060 |

---

## 4. Camera facts (measured by us)

- Capture is 1296×972; the pipeline works on a 640×480 view at about 30 fps.
- With the driver about 1.5 m away, the **face is about 50 px wide** in the 640×480 view. In one
  test the face was found in only 11 of 60 frames. The team is still tuning the tilt and height
  at the mirror.
- The 160° lens distorts the edges of the image. The live pipeline does not correct the
  distortion today; a calibration tool exists.
- Left / right always mean the **driver's** left / right. The image is never mirrored.
- How much of the hands, the steering wheel and the lap the camera sees has **not been measured**.

---

## 5. What runs on the Pi today (measured or estimated by us)

| Part | Pi time per frame |
|---|---|
| Face landmarks (468 points) | 4.4 ms, measured |
| Distraction classifier (224 px crop) | about 6 ms, estimated |
| Phone-at-ear checks (128 px crops) | about 5 ms, estimated, only while a call is suspected |

The face model already gives, every frame: face box and size, head yaw / pitch / roll, iris gaze,
a per-driver calibrated "eyes on the road" pose, and an alert when the eyes are off the road for
more than 2 s. You may use any of these or ignore them.

**Proposed budget for texting** (argue if you disagree): about **10 ms average CPU per camera
frame**, or an equivalent cost at a lower rate; **at most 100 MB extra RAM**; the face model must
stay at 15 fps or more.

---

## 6. What we already tried (history only)

This is to stop you repeating a failure. It is not a hint about what to do next.

- **Attempt 1:** a small image classifier on a crop around the driver's upper body, voting over
  1.5 s. It found texting often, but it also raised many false alarms on public test clips.
- **Attempt 2:** attempt 1 plus a second classifier on a fixed square below the chin, asking
  "is a phone in the hand?". This cut the false alarms but missed most texting (18 of 41 clips on
  one public test set).
- **On our real IR camera** the classifier labelled ordinary sitting as phone use most of the time
  (34 of 50 samples said "call" while the driver just sat). Texting was switched off on
  23 Nov 2026. Since then, looking down at a phone is caught only by the face model's "eyes off
  the road for more than 2 s" rule.

If you want to revisit either attempt, explain what would make it work this time.

---

## 7. How we measure

- **Clip-level recall:** the share of texting clips that raised a texting alert.
- **False alarms per hour:** wrong texting alerts per hour on clips with no texting.
- **Alert latency:** time from the start of texting to the alert.
- **Pi cost:** ms per frame, fps, CPU, RAM and temperature, with every model running.

Targets from the project report (you may argue for different ones): **85–90 % recall or more**, an
alert **within 1 s** of a sustained detection, overall system latency **under 500 ms**, and a
false-alarm rate low enough that drivers do not learn to ignore it.

---

## 8. What your part must output

One result per frame, read by fusion:

| Field | Type | Meaning |
|---|---|---|
| `texting` | bool | true only after texting has lasted long enough to be sure; fusion then sounds the continuous buzzer |
| `p_texting` | float or null | raw score for display and logs; never alerts on its own |

When the input is unusable, `texting` is false and `p_texting` is null. Timings are in seconds,
not frames, because the frame rate varies.

Code conventions: Python, pytest tests for every rule, ruff lint, no PyTorch at runtime. Work goes
on a git branch named `phone/<topic>`.

---

## 9. Who builds it

- **Astra** is the orchestrator. It owns the plan, hands each task to the worker, reviews each
  result and runs the checks.
- **Cursor** is the worker. It writes the code, tests and scripts from Astra's task briefs, one
  task at a time.
- If Cursor reaches its usage limit or stops partway through, **Astra continues the same task
  from the last checkpoint**. When Cursor is available again, Astra can hand it the next task.
