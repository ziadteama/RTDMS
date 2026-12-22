import { en } from '@/i18n/en';
import { voiceKey, type DriverState } from '@/pi/alert';
import { ALERT_PATTERNS } from '@/pi/types';

import { instruction } from './instruction';

const STATES: DriverState[] = ['offline', 'starting', 'noFace', 'attentive', 'distracted', 'warning', 'drowsy', 'phone'];

test('every alarm has an instruction, and no alarm has none', () => {
  for (const state of STATES)
    for (const pattern of ALERT_PATTERNS) {
      const line = instruction(pattern, state);
      expect(line === null).toBe(voiceKey(pattern, state) === null);
      if (line) expect(en[line.big]).toBeTruthy();
    }
});

test('the screen says what the voice says', () => {
  expect(instruction('continuous', 'phone')).toEqual({ big: 'do.phone', why: 'why.phone' });
  expect(instruction('repeated', 'drowsy')).toEqual({ big: 'do.drowsy', why: 'why.drowsy' });
  expect(instruction('max', 'drowsy')).toEqual({ big: 'do.max', why: 'why.drowsy' });
  expect(instruction('repeated', 'attentive')).toEqual({ big: 'do.generic', why: null });
});
