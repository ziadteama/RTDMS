---
title: Module - sound
tags:
  - sim
  - carla
  - module
  - audio
status: current
committed: false
module: sim/src/rtdms_sim/sound.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/sound.py
  - pi/src/rtdms_pi/buzzer.py
---

# Module - sound

Back to [[CARLA Simulator Docs]] · what is said: [[Module - explain]]

> [!warning] New, uncommitted
> `sound.py` is a new file in the working tree (16 Dec, decision D52 in [[Project Log 2026-11]]).

## Job

Plays two things on the laptop speakers:
- **The Pi's buzzer patterns.** It copies the `PatternPlayer` timings in `pi/src/rtdms_pi/buzzer.py`,
  so the sim sounds like the car's buzzer. The Pi runs with `--buzzer none` next to the sim.
- **A spoken explanation of what the car is doing.** The voice is Windows' own offline speech
  (System.Speech through PowerShell). Each phrase is made once into `sim/voice_cache/` and played with
  pygame.

With no audio device or no speech engine, the sim runs silent; the screen still explains everything
(`sim/src/rtdms_sim/sound.py:1-9`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `VOICE_DIR` | `sound.py:22` | `sim/voice_cache` (gitignored) |
| `RATE` | `sound.py:23` | 44100 Hz |
| `BUZZER_VOLUME, DUCKED_VOLUME` | `sound.py:24` | 0.30, and 0.08 while the voice speaks |
| `PATTERNS` | `sound.py:27-32` | (Hz, seconds) steps per pattern |
| `PS_SCRIPT` | `sound.py:34-50` | PowerShell: female voice if available, `Rate 1`, one WAV per line, written to `.part` then moved |
| `pattern_samples(steps, rate)` | `sound.py:53-70` | one loop as int16, 5 ms fades so tones do not click |
| `voice_file(text)` | `sound.py:73-74` | cache file named by a hash of the text |
| `synthesize(texts)` | `sound.py:77-101` | makes the missing phrases in one PowerShell run; timeout `30 + 10 × n` s (`sound.py:98`) |
| `Sound` | `sound.py:104-196` | buzzer loop on channel 0, voice on channel 1 |
| `Sound.prepare(texts)` | `sound.py:132-134` | makes the known phrases in the background at start |
| `Sound.set_buzzer(pattern)` | `sound.py:136-143` | loops the pattern until it changes |
| `Sound.say(text, now, urgent)` | `sound.py:145-154` | urgent lines cut in; others wait for the current one (only the newest waits); sets `caption` |
| `Sound.poll()` | `sound.py:156-167` | plays just-made phrases and the queued line; sets the ducking |

## Buzzer patterns

| Pattern | Steps | Heard as |
|---|---|---|
| `short_beep` | 800 Hz 0.25 s, silence 2.75 s | one beep every 3 s |
| `repeated` | 800 Hz 0.25 s, silence 0.25 s | fast beeps |
| `continuous` | 1200 Hz 1.0 s (looped) | continuous tone |
| `max` | 1200 Hz 0.15 s, 1800 Hz 0.15 s | two-tone alarm |

From `sound.py:27-32`. The app sets the buzzer to the Pi's pattern when online, else `none`
(`app.py:551-552`).

## Inputs and outputs

- **In:**
  - the pattern from `PiState`;
  - `(text, urgent)` from `Announcer`;
  - the phrase list from `known_phrases()`.
- **Out:**
  - audio;
  - `caption` for the subtitle;
  - WAV files in `sim/voice_cache/`.

> [!note] Phrases are made before they are needed
> `prepare()` makes every known phrase in the background at start (`app.py:398`). A phrase not in
> the cache yet is made on first use and played when it is ready, if it is still the latest line
> (`sound.py:156-162`, `:173-192`).

## Tests

No unit tests. `--no-sound` turns it off (`app.py:176-178`).
