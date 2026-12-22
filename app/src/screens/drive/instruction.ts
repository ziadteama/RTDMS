/** What the driving screen tells the driver. Same choice as the voice line, so eye and ear agree. */
import type { StringKey } from '@/i18n';
import { voiceKey, type DriverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';

const DO: Record<string, StringKey> = {
  'voice.phone': 'do.phone',
  'voice.drowsy': 'do.drowsy',
  'voice.max': 'do.max',
  'voice.distracted': 'do.distracted',
  'voice.generic': 'do.generic',
};
const WHY: Partial<Record<DriverState, StringKey>> = {
  distracted: 'why.distracted',
  noFace: 'why.noFace',
  phone: 'why.phone',
  drowsy: 'why.drowsy',
  warning: 'why.warning',
};

/** `why` is null when the state does not explain the alarm (a test alert): show the unit's own reason. */
export function instruction(pattern: AlertPattern, state: DriverState): { big: StringKey; why: StringKey | null } | null {
  const key = voiceKey(pattern, state);
  return key ? { big: DO[key] ?? 'do.generic', why: WHY[state] ?? null } : null;
}
