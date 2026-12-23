/**
 * Recorded Egyptian Arabic voice (ADR-023). Input: a voice line's key. Output: that clip plays,
 * or `fallback` runs so the driver still hears the phone's own voice. The clips ship in the app;
 * nothing is generated or downloaded while driving. Lines and recording: assets/voice/README.md.
 */
import type { AudioPlayer } from 'expo-audio';

import type { StringKey } from '@/i18n';

const CLIPS = {
  phone: require('../../assets/voice/phone.mp3') as number,
  drowsy: require('../../assets/voice/drowsy.mp3') as number,
  distracted: require('../../assets/voice/distracted.mp3') as number,
  hands: require('../../assets/voice/hands.mp3') as number,
  general: require('../../assets/voice/general.mp3') as number,
  danger: require('../../assets/voice/danger.mp3') as number,
  sos30: require('../../assets/voice/sos-30.mp3') as number,
  sos10: require('../../assets/voice/sos-10.mp3') as number,
  sosSoon: require('../../assets/voice/sos-soon.mp3') as number,
};
export type Clip = keyof typeof CLIPS;

const BY_KEY: Partial<Record<StringKey, Clip>> = {
  'voice.phone': 'phone',
  'voice.drowsy': 'drowsy',
  'voice.distracted': 'distracted',
  'voice.drinking': 'hands',
  'voice.generic': 'general',
  'voice.max': 'danger',
};

/** A clip that has not started by now is given up on. */
export const START_LIMIT_MS = 500;

/** The recording for a line, or null when only the phone's own voice can say it. */
export function clipFor(key: StringKey, params?: Record<string, string | number>): Clip | null {
  if (key !== 'voice.sos') return BY_KEY[key] ?? null;
  // The screen may open a second or two into the countdown; any other time gets no number.
  const s = Number(params?.s);
  if (s >= 28 && s <= 30) return 'sos30';
  if (s >= 9 && s <= 10) return 'sos10';
  return 'sosSoon';
}

const players = new Map<Clip, AudioPlayer>();
let current: AudioPlayer | null = null;
let startTimer: ReturnType<typeof setTimeout> | null = null;

/** Loads every clip so an alert starts at once. Safe to call again; a failure means fallback. */
export function loadClips(): void {
  if (players.size) return;
  try {
    // Loaded here, not at the top: a build without the native module must keep its English voice.
    const audio = require('expo-audio') as typeof import('expo-audio');
    // Alerts also speak with the screen off, over quieter music.
    void audio.setAudioModeAsync({ shouldPlayInBackground: true, interruptionMode: 'duckOthers', playsInSilentMode: true }).catch(() => undefined);
    for (const clip of Object.keys(CLIPS) as Clip[]) players.set(clip, audio.createAudioPlayer(CLIPS[clip]));
  } catch {
    players.clear();
  }
}

export function stopClip(): void {
  if (startTimer) clearTimeout(startTimer);
  startTimer = null;
  const player = current;
  current = null;
  try {
    // Also drops a start still waiting for a phone call to end, which would play a stale alert.
    player?.pause();
  } catch {
    // Released player: nothing is playing.
  }
}

export function playClip(clip: Clip, fallback: () => void): void {
  stopClip();
  loadClips();
  const player = players.get(clip);
  if (!player) return fallback();
  current = player;
  const giveUp = () => {
    if (current !== player) return;
    stopClip();
    fallback();
  };
  startTimer = setTimeout(() => {
    startTimer = null;
    let started = false;
    try {
      started = player.playing || player.currentTime > 0;
    } catch {
      // Treated as not started.
    }
    if (!started) giveUp();
  }, START_LIMIT_MS);
  void (async () => {
    try {
      await player.seekTo(0);
      if (current === player) player.play();
    } catch {
      giveUp();
    }
  })();
}
