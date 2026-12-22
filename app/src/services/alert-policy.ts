/**
 * FR-ALT-1, 3, 4, 5. What the phone does about the unit's AlertPattern: which category it belongs
 * to, what it says, and whether this driver's settings let it sound. Pure.
 */
import type { StringKey } from '@/i18n';
import { ALERT_PRESENTATION, isEscalation, type DriverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';
import type { AlertCategory, AlertPreference, Settings } from '@/state/settings';

export type AlertState = { pattern: AlertPattern | null; episode: number | null; voicedAt: number };
export const initialAlertState: AlertState = { pattern: null, episode: null, voicedAt: -Infinity };

/** Pure transition decision; repeated payloads never restart the cadence. */
export function decideAlert(previous: AlertState, pattern: AlertPattern | null, episode: number | null, now: number) {
  const changed = pattern !== previous.pattern || episode !== previous.episode;
  const present = pattern !== null && pattern !== 'none' &&
    ((episode !== null && episode !== previous.episode) || isEscalation(previous.pattern, pattern));
  return {
    changed,
    present,
    stop: changed && (pattern === null || pattern === 'none'),
    state: { pattern, episode, voicedAt: present ? now : previous.voicedAt },
  };
}

export function repeatVoice(state: AlertState, now: number): boolean {
  return state.pattern !== null && ALERT_PRESENTATION[state.pattern].repeatMs !== null && now - state.voicedAt >= 8000;
}

/** Fusion's own reasons first; the driver state only when they name no category. */
export function alertCategory(reasons: readonly string[], state: DriverState): AlertCategory | null {
  const has = (part: string) => reasons.some((r) => r.includes(part));
  if (has('phone')) return 'phone';
  if (has('drowsy') || has('break reminder')) return 'drowsiness';
  if (has('distracted')) return 'distraction';
  if (has('drink')) return 'drinking';
  if (state === 'phone') return 'phone';
  if (state === 'drowsy' || state === 'warning') return 'drowsiness';
  if (state === 'distracted' || state === 'noFace') return 'distraction';
  return null;
}

/** One choice for screen, voice and notification, so eye and ear agree. `why` null = show the unit's reason. */
export function alertLine(pattern: AlertPattern, category: AlertCategory | null, state: DriverState):
  { big: StringKey; why: StringKey | null; voice: StringKey } | null {
  if (pattern === 'none') return null;
  if (pattern === 'max') return { big: 'do.max', why: 'why.max', voice: 'voice.max' };
  switch (category) {
    case 'phone':
      return { big: 'do.phone', why: 'why.phone', voice: 'voice.phone' };
    case 'drowsiness':
      return { big: 'do.drowsy', why: state === 'warning' ? 'why.warning' : 'why.drowsy', voice: 'voice.drowsy' };
    case 'distraction':
      return { big: 'do.distracted', why: state === 'noFace' ? 'why.noFace' : 'why.distracted', voice: 'voice.distracted' };
    case 'drinking':
      return { big: 'do.drinking', why: 'why.drinking', voice: 'voice.drinking' };
    default:
      return { big: 'do.generic', why: null, voice: 'voice.generic' };
  }
}

export type Output = { sound: boolean; vibration: boolean };

/** null = the driver turned this category off. The strongest alarm ignores every switch. */
export function alertOutput(pattern: AlertPattern, category: AlertCategory | null,
  alerts: Record<AlertCategory, AlertPreference>): Output | null {
  if (pattern === 'none') return null;
  const choice = category ? alerts[category] : undefined;
  if (pattern === 'max' || !choice) return { sound: true, vibration: true };
  return choice.enabled ? { sound: choice.sound, vibration: choice.vibration } : null;
}

/** The same mild alert does not sound again inside this window. */
export const REMINDER_GAP_MS = 60_000;
export const GENTLE_GAP_MS = 180_000;
export const GENTLE_MS = 7 * 24 * 3600_000;

export type Gentle = Pick<Settings, 'gentleStart' | 'gentleStartedAt'>;
export const gentleActive = (s: Gentle, now: number) =>
  s.gentleStart && (s.gentleStartedAt === null || now - s.gentleStartedAt < GENTLE_MS);
export const gentleFinished = (s: Gentle, now: number) =>
  s.gentleStartedAt !== null && now - s.gentleStartedAt >= GENTLE_MS;

/** Only reminders (short_beep) are ever held back; strong warnings never are. */
export function suppressed(pattern: AlertPattern, lastAt: number | undefined, settings: Gentle, now: number): boolean {
  return pattern === 'short_beep' && lastAt !== undefined &&
    now - lastAt < (gentleActive(settings, now) ? GENTLE_GAP_MS : REMINDER_GAP_MS);
}
