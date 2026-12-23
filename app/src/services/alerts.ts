/**
 * Phone-side alert output (FR-ALT-2). Input: fusion's AlertPattern. When the pattern escalates the
 * phone vibrates, speaks a recorded Egyptian Arabic line (ADR-023; the phone's English voice if
 * the clip fails) and posts a notification, following the driver's choices
 * for that category, at the same moment the unit's buzzer sounds.
 */
import * as Speech from 'expo-speech';
import { AppState, Platform, Vibration } from 'react-native';

import SahiNative, { type NotifyChannel } from '@modules/sahi-native';
import { t, translateReason, type StringKey } from '@/i18n';
import { ALERT_PRESENTATION, driverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';
import { useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { alertCategory, alertLine, alertOutput, decideAlert, initialAlertState, repeatVoice, suppressed, type Output } from './alert-policy';
import { clipFor, loadClips, playClip, stopClip } from './voice-clips';

const NOTIFICATION_ID = 1001;

/** Longer as severity rises. */
export const VIBRATION: Record<Exclude<AlertPattern, 'none'>, number[]> = {
  short_beep: [0, 200],
  repeated: [0, 300, 150, 300],
  continuous: [0, 400, 150, 400, 150, 400],
  max: [0, 600, 150, 600, 150, 600],
};

function channel(pattern: AlertPattern, out: Output): NotifyChannel {
  if (pattern === 'max') return 'alerts_max';
  if (out.sound) return out.vibration ? 'alerts' : 'alerts_sound';
  return out.vibration ? 'alerts_vib' : 'alerts_quiet';
}

let speechRequest = 0;
function stopSpeech(): void {
  speechRequest += 1;
  stopClip();
  void Speech.stop().catch(() => undefined);
}

function say(key: StringKey, params?: Record<string, string | number>): void {
  const request = ++speechRequest;
  stopClip();
  const clip = clipFor(key, params);
  if (!clip) return sayInEnglish(t(key, params), request);
  void Speech.stop().catch(() => undefined);
  playClip(clip, () => sayInEnglish(t(key, params), request));
}

function sayInEnglish(line: string, request: number): void {
  void (async () => {
    try {
      await Speech.stop();
    } catch {
      // Android TTS often rejects stop when idle; still speak.
    }
    if (request !== speechRequest) return;
    try {
      Speech.speak(line, { language: 'en-US', volume: 1, rate: 1.0, pitch: 1.0 });
    } catch {
      // TTS missing or muted: the notification sound still covers it.
    }
  })();
}

/** Spoken line outside the alert ladder (SOS countdown). No setting silences it. */
export function speak(key: StringKey, params?: Record<string, string | number>): void {
  say(key, params);
}

/** What the unit is saying right now, in the driver's words. */
function current(pattern: AlertPattern) {
  const live = useLive.getState();
  const state = driverState(live.status, live.connection === 'online');
  const reasons = live.alert?.reasons ?? [];
  const category = alertCategory(reasons, state);
  return { category, line: alertLine(pattern, category, state), reasons };
}

export function presentAlert(pattern: AlertPattern, { voice = true, notify = true } = {}): void {
  const { category, line, reasons } = current(pattern);
  const out = alertOutput(pattern, category, useSettings.getState().alerts);
  if (!out || !line || pattern === 'none') return;
  if (out.vibration && Platform.OS !== 'web') Vibration.vibrate(VIBRATION[pattern]);
  if (voice && out.sound) say(line.voice);
  // Media volume is often 0, so the notification channel sounds too (cancel first so Android
  // re-alerts on the same id). With the screen off it also carries the vibration.
  const background = AppState.currentState !== 'active';
  if (notify && SahiNative && (background || out.sound)) {
    SahiNative.cancel(NOTIFICATION_ID);
    SahiNative.notify(NOTIFICATION_ID, channel(pattern, out), t(line.big).replace('\n', ' '),
      line.why ? t(line.why) : reasons.map(translateReason).join(', ') || t(line.voice), null);
    if (!background) setTimeout(() => SahiNative?.cancel(NOTIFICATION_ID), 2000);
  }
}

export function startAlertEngine(): () => void {
  loadClips();
  let state = initialAlertState;
  let muted = false;
  let repeat: ReturnType<typeof setInterval> | null = null;
  /** When each category last sounded a reminder. */
  const reminded = new Map<string, number>();
  const clearRepeat = () => { if (repeat) clearInterval(repeat); repeat = null; };
  const stop = () => { stopSpeech(); Vibration.cancel(); SahiNative?.cancel(NOTIFICATION_ID); };
  const update = () => {
    const s = useLive.getState();
    const pattern = !s.calibrating && s.connection === 'online' ? (s.alert?.pattern ?? null) : null;
    const now = Date.now();
    const decision = decideAlert(state, pattern, pattern ? (s.alert?.episode ?? null) : null, now);
    if (s.calibrating && !muted) stop();
    muted = s.calibrating;
    state = decision.state;
    if (!decision.changed) return;
    clearRepeat();
    if (decision.stop && !muted) stop();
    if (decision.present && pattern) {
      const key = current(pattern).category ?? 'other';
      if (!suppressed(pattern, reminded.get(key), useSettings.getState(), now)) {
        if (pattern === 'short_beep') reminded.set(key, now);
        presentAlert(pattern);
      }
    }
    const ms = pattern ? ALERT_PRESENTATION[pattern].repeatMs : null;
    if (ms && pattern) repeat = setInterval(() => {
      const voice = repeatVoice(state, Date.now());
      if (voice) state = { ...state, voicedAt: Date.now() };
      presentAlert(pattern, { voice, notify: false });
    }, ms);
  };
  const unsub = useLive.subscribe(update);
  update();
  return () => { unsub(); clearRepeat(); stop(); };
}
