// SAH-7 / ADR-013. Only the non-Android fallback can open a composer.
import { Linking, Platform } from 'react-native';
import SahiNative, { type SosJson, type SosSnapshot, type SosStart } from '@modules/sahi-native';
import { buildSosSms } from './sos-message';

let local: SosSnapshot | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((fn) => fn());
export const active = (s?: SosSnapshot) => s?.stage === 'COUNTDOWN' || s?.stage === 'DISPATCHING';
const decode = (value?: SosJson<SosSnapshot[]>): SosSnapshot[] => value ? JSON.parse(value) : [];

export function snapshots(resume = false): SosSnapshot[] {
  const rows = decode(resume ? SahiNative?.resumeSos?.() : SahiNative?.currentSos?.());
  if (local) rows.push({ ...local, remaining: local.deadline - Date.now() });
  return rows;
}

export function watchSos(fn: () => void) {
  listeners.add(fn);
  const sub = SahiNative?.addListener?.('onSosChange', fn);
  return () => { listeners.delete(fn); sub?.remove(); };
}

export function clearSos() {
  SahiNative?.clearSos?.();
  clearTimeout(timer);
  local = undefined;
  dispatch = undefined;
}

let dispatch: (() => void) | undefined;
export function startSos(input: SosStart, demo: boolean): SosSnapshot {
  const running = snapshots().find(active);
  if (running) return running;
  const trigger = Date.now();
  if (!demo && Platform.OS === 'android' && process.env.NODE_ENV !== 'test') {
    if (!SahiNative?.startSos) throw new Error('SOS unavailable');
    local = undefined;
    dispatch = undefined;
    const row = decode(SahiNative.startSos(JSON.stringify(input) as SosJson<SosStart>)).slice(-1)[0];
    if (!row) throw new Error('Missing SOS record');
    return row;
  }
  const remaining = input.kind === 'manual' ? 10000 : input.seconds * 1000;
  const { kind, uuid, id, fix } = input;
  local = { kind, uuid, id, demo, trigger, remaining, deadline: trigger + remaining, stage: 'COUNTDOWN',
    contacts: input.contacts.map(({ id, phone, name }) => ({ id, phone, name, state: 'QUEUED' })) };
  dispatch = () => {
    if (local?.uuid !== uuid || local.stage !== 'COUNTDOWN') return;
    clearTimeout(timer);
    local = { ...local, stage: 'DISPATCHED', contacts: local.contacts.map(c => ({ ...c, state: 'UNKNOWN' })) };
    dispatch = undefined;
    if (!demo && local.contacts.length) {
      const body = buildSosSms({ kind, date: new Date(trigger), ...fix, old: !!fix && (Date.now() - fix.at > 120000 || Date.now() < fix.at) });
      const numbers = local.contacts.map(c => c.phone).join(',');
      void Linking.openURL(`sms:${numbers}${Platform.OS === 'ios' ? '&' : '?'}body=${encodeURIComponent(body)}`).catch(() => {});
    }
    emit();
  };
  timer = setTimeout(dispatch, remaining);
  return local;
}

export function command(uuid: string, cancel: boolean) {
  if (local?.uuid !== uuid) {
    return decode(cancel ? SahiNative?.cancelSos(uuid) : SahiNative?.sendNow(uuid)).find(s => s.uuid === uuid);
  }
  if (cancel && local.stage === 'COUNTDOWN') {
    clearTimeout(timer);
    dispatch = undefined;
    local = { ...local, stage: 'CANCELLED' };
    emit();
  } else if (!cancel) dispatch?.();
  return local;
}
