"""Laptop speakers: the Pi's buzzer patterns and a spoken explanation of what the car is doing.

The buzzer copies `pi/src/rtdms_pi/buzzer.py` PatternPlayer timings, so the sim sounds like the
car's buzzer (the Pi runs with `--buzzer none` beside the sim). The voice is Windows' own offline
speech (System.Speech through PowerShell): each phrase is made once into `sim/voice_cache/` and
played with pygame. No audio device, or no speech engine: the sim runs silent, the screen still
explains everything.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np
import pygame

VOICE_DIR = Path(__file__).resolve().parents[2] / "voice_cache"
RATE = 44100
BUZZER_VOLUME, DUCKED_VOLUME = 0.30, 0.08

# pattern: list of (tone Hz or 0, seconds), looped. Same timings as the Pi's PatternPlayer.
PATTERNS: dict[str, list[tuple[int, float]]] = {
    "short_beep": [(800, 0.25), (0, 2.75)],
    "repeated": [(800, 0.25), (0, 0.25)],
    "continuous": [(1200, 1.0)],
    "max": [(1200, 0.15), (1800, 0.15)],
}

PS_SCRIPT = r"""
param([string]$List)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female) } catch {}
$s.Rate = 1
foreach ($line in [System.IO.File]::ReadAllLines($List, [System.Text.Encoding]::UTF8)) {
  $parts = $line -split "`t", 2
  if ($parts.Count -ne 2) { continue }
  $tmp = $parts[0] + '.part'
  $s.SetOutputToWaveFile($tmp)
  $s.Speak($parts[1])
  $s.SetOutputToNull()
  Move-Item -Force -LiteralPath $tmp -Destination $parts[0]
}
$s.Dispose()
"""


def pattern_samples(steps: list[tuple[int, float]], rate: int = RATE) -> np.ndarray:
    """One loop of a buzzer pattern as int16 samples; 5 ms fades so the tones do not click."""
    out = []
    for hz, sec in steps:
        n = int(rate * sec)
        if hz == 0:
            out.append(np.zeros(n))
            continue
        t = np.arange(n) / rate
        wave = np.sign(np.sin(2 * np.pi * hz * t)) * 0.6 + np.sin(2 * np.pi * hz * t) * 0.4
        fade = min(n // 2, int(rate * 0.005))
        env = np.ones(n)
        env[:fade] = np.linspace(0, 1, fade)
        env[n - fade :] = np.linspace(1, 0, fade)
        if len(steps) == 1:  # continuous: the loop seam must not dip
            env[:] = 1.0
        out.append(wave * env)
    return (np.concatenate(out) * 0.5 * 32767).astype(np.int16)


def voice_file(text: str) -> Path:
    return VOICE_DIR / f"{hashlib.sha1(text.encode()).hexdigest()[:16]}.wav"


def synthesize(texts: list[str]) -> None:
    """Makes the missing phrases (blocking; one PowerShell run for all of them)."""
    todo = [t for t in dict.fromkeys(texts) if not voice_file(t).exists()]
    if not todo or sys.platform != "win32":
        return
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        script, listing = Path(d) / "say.ps1", Path(d) / "list.txt"
        script.write_text(PS_SCRIPT, encoding="utf-8")
        listing.write_text("\n".join(f"{voice_file(t)}\t{t}" for t in todo), encoding="utf-8")
        subprocess.run(  # noqa: S603 - fixed command, our own script
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                str(listing),
            ],
            capture_output=True,
            timeout=30 + 10 * len(todo),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )


class Sound:
    """Buzzer loop on one channel, voice on another; the buzzer ducks while the voice speaks."""

    def __init__(self, enabled: bool = True) -> None:
        self.ok = False
        self.pattern = "none"
        self.caption: tuple[float, str] | None = None  # (spoken at, text) for the subtitle
        self._buzz: dict[str, pygame.mixer.Sound] = {}
        self._queued: str | None = None
        self._lock = threading.Lock()
        self._ready: list[str] = []  # texts whose wav was just made, to play next poll
        self._making: set[str] = set()
        if not enabled:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 2, 1024)
            freq, _, channels = pygame.mixer.get_init()
            pygame.mixer.set_num_channels(4)
            for name, steps in PATTERNS.items():
                mono = pattern_samples(steps, freq)
                arr = np.repeat(mono[:, None], channels, axis=1) if channels > 1 else mono
                self._buzz[name] = pygame.sndarray.make_sound(np.ascontiguousarray(arr))
            self.buzz_ch, self.voice_ch = pygame.mixer.Channel(0), pygame.mixer.Channel(1)
            self.ok = True
        except (pygame.error, ValueError) as e:
            print(f"sound off: {e}")

    def prepare(self, texts: list[str]) -> None:
        """Makes the known phrases in the background, so the first alert speaks at once."""
        threading.Thread(target=self._make, args=(list(texts), False), daemon=True).start()

    def set_buzzer(self, pattern: str) -> None:
        if not self.ok or pattern == self.pattern:
            return
        self.pattern = pattern
        self.buzz_ch.stop()
        if pattern in self._buzz:
            self.buzz_ch.play(self._buzz[pattern], loops=-1)
            self._volume()

    def say(self, text: str, now: float, urgent: bool = False) -> None:
        """Urgent phrases cut in; others wait for the current phrase (only the newest waits)."""
        self.caption = (now, text)
        if not self.ok:
            return
        if urgent or not self.voice_ch.get_busy():
            self._queued = None
            self._play(text)
        else:
            self._queued = text

    def poll(self) -> None:
        if not self.ok:
            return
        with self._lock:
            ready, self._ready = self._ready, []
        for text in ready:  # made just now: play it if it is still the latest request
            if self.caption is not None and self.caption[1] == text:
                self._play(text)
        if self._queued is not None and not self.voice_ch.get_busy():
            text, self._queued = self._queued, None
            self._play(text)
        self._volume()

    def close(self) -> None:
        if self.ok:
            pygame.mixer.stop()

    def _play(self, text: str) -> None:
        f = voice_file(text)
        if f.exists():
            try:
                self.voice_ch.play(pygame.mixer.Sound(str(f)))
            except pygame.error:
                pass
        elif text not in self._making:
            self._making.add(text)
            threading.Thread(target=self._make, args=([text], True), daemon=True).start()
        self._volume()

    def _make(self, texts: list[str], play: bool) -> None:
        try:
            synthesize(texts)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"voice: {e}")
        if play:
            with self._lock:
                self._ready += [t for t in texts if voice_file(t).exists()]

    def _volume(self) -> None:
        busy = self.voice_ch.get_busy()
        self.buzz_ch.set_volume(DUCKED_VOLUME if busy else BUZZER_VOLUME)
