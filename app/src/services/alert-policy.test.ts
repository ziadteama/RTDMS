import { en } from '@/i18n/en';
import { ALERT_PRESENTATION, type DriverState } from '@/pi/alert';
import { ALERT_PATTERNS, type AlertPattern } from '@/pi/types';
import type { AlertCategory, AlertPreference } from '@/state/settings';

import { alertCategory, alertLine, alertOutput, gentleActive, GENTLE_MS, suppressed } from './alert-policy';
import { VIBRATION } from './alerts';

jest.mock('@modules/sahi-native', () => null);

const STATES: DriverState[] = ['offline', 'starting', 'noFace', 'attentive', 'distracted', 'warning', 'drowsy', 'phone'];
const CATEGORIES: (AlertCategory | null)[] = ['drowsiness', 'distraction', 'phone', 'drinking', null];
const LADDER = ALERT_PATTERNS.slice(1) as Exclude<AlertPattern, 'none'>[];

test('every alarm has words and no alarm has none', () => {
  for (const state of STATES)
    for (const category of CATEGORIES)
      for (const pattern of ALERT_PATTERNS) {
        const line = alertLine(pattern, category, state);
        expect(line === null).toBe(pattern === 'none');
        if (line) for (const key of [line.big, line.voice, line.why ?? line.big]) expect(en[key]).toBeTruthy();
      }
});

test('words follow the unit’s reason before the driver state; the strongest alarm has its own', () => {
  expect(alertCategory(['phone texting', 'face distracted'], 'attentive')).toBe('phone');
  expect(alertCategory(['face drowsy'], 'distracted')).toBe('drowsiness');
  expect(alertCategory([], 'noFace')).toBe('distraction');
  expect(alertCategory(['vehicle weaving'], 'attentive')).toBeNull();
  expect(alertLine('max', 'phone', 'phone')?.big).toBe('do.max');
});

test('the phone is never quieter as severity rises', () => {
  const total = (p: Exclude<AlertPattern, 'none'>) => VIBRATION[p].reduce((a, b) => a + b, 0);
  for (let i = 1; i < LADDER.length; i++) {
    expect(total(LADDER[i]!)).toBeGreaterThanOrEqual(total(LADDER[i - 1]!));
    const before = ALERT_PRESENTATION[LADDER[i - 1]!].repeatMs ?? Infinity;
    expect(ALERT_PRESENTATION[LADDER[i]!].repeatMs ?? Infinity).toBeLessThanOrEqual(before);
  }
});

test('no setting silences the strongest alarm', () => {
  const off: AlertPreference = { enabled: false, sensitivity: 'low', sound: false, vibration: false };
  const alerts = { drowsiness: off, distraction: off, phone: off, drinking: off };
  for (const category of CATEGORIES) expect(alertOutput('max', category, alerts)).toEqual({ sound: true, vibration: true });
  expect(alertOutput('continuous', 'phone', alerts)).toBeNull();
  // An alarm the app cannot place in a category is never muted.
  expect(alertOutput('repeated', null, alerts)).toEqual({ sound: true, vibration: true });
});

test('gentle start spaces out reminders only, and ends by itself', () => {
  const settings = { gentleStart: true, gentleStartedAt: 0 };
  expect(suppressed('short_beep', 0, settings, 120_000)).toBe(true);
  expect(suppressed('short_beep', 0, settings, 181_000)).toBe(false);
  for (const p of ['repeated', 'continuous', 'max'] as const) expect(suppressed(p, 0, settings, 1000)).toBe(false);
  expect(gentleActive(settings, GENTLE_MS)).toBe(false);
  expect(suppressed('short_beep', GENTLE_MS, settings, GENTLE_MS + 120_000)).toBe(false);
  expect(suppressed('short_beep', undefined, settings, 0)).toBe(false);
});
