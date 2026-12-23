// SAH-7 / ADR-013. Only the non-Android fallback can open a composer.
import { Linking, Platform } from 'react-native';
import SahiNative, { type SosJson, type SosSnapshot, type SosStart } from '@modules/sahi-native';
import { buildAllClearSms, buildSosSms } from './sos-message';

let local: SosSnapshot | undefined;
let localStart: SosStart | undefined;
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
  if (SahiNative?.clearSos?.() === false) return false;
  clearTimeout(timer);
  local = undefined;
  dispatch = undefined;
  return true;
}

function compose(phones: string[], body: string) {
  void Linking.openURL(`sms:${phones.join(',')}${Platform.OS === 'ios' ? '&' : '?'}body=${encodeURIComponent(body)}`).catch(() => {});
}

let dispatch: (() => void) | undefined;
export function startSos(input: SosStart, demo: boolean): SosSnapshot {
  const trigger = Date.now();
  if (!demo && Platform.OS === 'android' && process.env.NODE_ENV !== 'test') {
    if (!SahiNative?.startSos) throw new Error('SOS unavailable');
    local = undefined;
    dispatch = undefined;
    const rows = decode(SahiNative.startSos(JSON.stringify(input) as SosJson<SosStart>));
    const row = rows.find(active) ?? rows.at(-1);
    if (!row) throw new Error('Missing SOS record');
    return row;
  }
  const running = snapshots().find(active);
  if (running) return running;
  const remaining = input.kind === 'manual' ? 10000 : input.seconds * 1000;
  const { kind, uuid, id, fix, contactsUnavailable } = input;
  localStart = input;
  local = { kind, uuid, id, demo, trigger, remaining, deadline: trigger + remaining, stage: 'COUNTDOWN', location: fix, contactsUnavailable,
    contacts: input.contacts.map(({ id, phone, name }) => ({ id, phone, name, state: 'QUEUED' })) };
  dispatch = () => {
    if (local?.uuid !== uuid || local.stage !== 'COUNTDOWN') return;
    clearTimeout(timer);
    local = { ...local, stage: 'DISPATCHED', dispatchedAt: Date.now(),
      contacts: local.contacts.map(c => ({ ...c, state: 'UNKNOWN', tried: true })) };
    dispatch = undefined;
    if (!demo && local.contacts.length) {
      compose(local.contacts.map(c => c.phone),
        buildSosSms({ kind, name: input.driver, trigger, now: Date.now(), fix }));
    }
    emit();
  };
  timer = setTimeout(dispatch, remaining);
  return local;
}

export function command(uuid: string, cancel: boolean) {
  if (local?.uuid !== uuid) {
    const row = decode(cancel ? SahiNative?.cancelSos(uuid) : SahiNative?.sendNow(uuid)).find(s => s.uuid === uuid);
    if (row) emit();
    return row;
  }
  if (cancel && local.stage === 'COUNTDOWN') {
    clearTimeout(timer);
    dispatch = undefined;
    local = { ...local, stage: 'CANCELLED' };
    emit();
  } else if (!cancel) dispatch?.();
  return local;
}

/** FR-SOS-6. Tell everyone the SOS reached, or may have reached, that the driver is OK. */
export function allClear(uuid: string) {
  if (local?.uuid !== uuid) return decode(SahiNative?.allClearSos(uuid)).find(s => s.uuid === uuid);
  if (local.stage !== 'DISPATCHED' || local.cleared) return local;
  local = { ...local, cleared: true, contacts: local.contacts.map(c => ({ ...c, clear: 'UNKNOWN' })) };
  if (!local.demo && local.contacts.length) {
    compose(local.contacts.map(c => c.phone), buildAllClearSms({ name: localStart?.driver, now: Date.now(),
      trigger: local.trigger, fix: localStart?.fix }));
  }
  emit();
  return local;
}

/** A composer's outcome is never known, so only the Android engine can retry a failure. */
export function retry(uuid: string, contactId: string) {
  return decode(SahiNative?.retrySos(uuid, contactId)).find(s => s.uuid === uuid);
}
