/**
 * Secure pairing against pi-link contract 1.8: characteristic 0c `pairing`, the claim and owner
 * writes on 09 `auth`, and `forget_owner`. One unit, one owner. Secrets live in SecureStore only.
 */
import { holdBleLink } from '@/services/ble-link';
import { useSecure } from '@/state/secure';
import { DEFAULT_BASE_URL, useSettings } from '@/state/settings';

import type { BleLink, BleUnit, PairingGatt } from './ble/types';
import { UNIT_BLE_NAME } from './ble/uuids';
import { deriveWifiPassword, newOwnerSecret, type UnitLabel } from './pairing-code';

export type PairingState = { state: 'unowned' | 'owned'; windowOpen: boolean; secondsLeft: number };
/** Why the unit refused (contract), or what stopped us from hearing its answer. */
export type Rejection = 'window_closed' | 'wrong_code' | 'owned' | 'rate_limited' | 'bad_request';
export type ClaimResult = 'paired' | Rejection | 'update' | 'connection';
export type Found =
  | { kind: 'ready'; unit: BleUnit; secondsLeft: number }
  | { kind: 'mine'; unit: BleUnit }
  /** Seen, unowned, but nobody has pressed its button yet. */
  | { kind: 'waiting' | 'owned' | 'update' | 'none' };

const REJECTIONS: readonly string[] = ['window_closed', 'wrong_code', 'owned', 'rate_limited', 'bad_request'];
const obj = (v: unknown): Record<string, unknown> | null =>
  typeof v === 'object' && v !== null && !Array.isArray(v) ? (v as Record<string, unknown>) : null;

/** ble-plx: the unit has no such characteristic (302 service, 404 characteristic). */
const missing = (error: unknown) => [302, 404].includes(Number(obj(error)?.errorCode));

/** 'update' = an older unit (no 0c, or another contract). Throws on a lost link. */
export async function readPairing(gatt: PairingGatt): Promise<PairingState | 'update'> {
  let value: unknown;
  try {
    value = await gatt.read('pairing');
  } catch (error) {
    if (missing(error)) return 'update';
    throw error;
  }
  const v = obj(value);
  if (!v || v.contract !== 1 || (v.state !== 'unowned' && v.state !== 'owned') || typeof v.window_open !== 'boolean') return 'update';
  const left = typeof v.seconds_left === 'number' && Number.isFinite(v.seconds_left) ? Math.max(0, v.seconds_left) : 0;
  return { state: v.state, windowOpen: v.window_open && left > 0, secondsLeft: left };
}

/** Write 09, then read the outcome there: the unit answers a refused write with a bare ATT error. */
async function writeAndRead(gatt: PairingGatt, write: () => Promise<void>, wait: (ms: number) => Promise<void>, expectedSeq?: number): Promise<'ok' | Rejection | 'connection'> {
  const refused = await write().then(() => false, () => true);
  for (let i = 0; i < 10; i++) {
    const v = obj(await gatt.read('auth'));
    if (!v) break;
    if (v.pending !== true && (expectedSeq === undefined || v.seq === expectedSeq)) {
      if (v.ok === true) return 'ok';
      if (typeof v.reason === 'string' && REJECTIONS.includes(v.reason)) return v.reason as Rejection;
      return refused ? 'bad_request' : 'connection';
    }
    await wait(300);
  }
  return 'connection';
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** Connect, run, always disconnect. */
export async function withUnit<T>(link: BleLink, id: string, run: (gatt: PairingGatt) => Promise<T>): Promise<T> {
  const gatt = await link.open(id);
  try {
    return await run(gatt);
  } finally {
    await gatt.close().catch(() => {});
  }
}

const authenticate = (gatt: PairingGatt, token: string, wait: (ms: number) => Promise<void> = sleep) =>
  writeAndRead(gatt, () => gatt.write('auth', { token, contract: 1 }), wait);

/**
 * One scan pass. Prefers a unit that can be claimed now; a unit we already own (our owner secret
 * opens it) counts as ours.
 */
export async function lookForUnit(link: BleLink, ms = 3000): Promise<Found> {
  const mine = useSecure.getState().piToken;
  const units = await link.scan(UNIT_BLE_NAME, ms);
  let other: Found = { kind: 'none' };
  const rank = { none: 0, update: 1, owned: 2, waiting: 3 };
  const note = (kind: 'update' | 'owned' | 'waiting') => {
    if (other.kind === 'none' || (other.kind in rank && rank[kind] > rank[other.kind as keyof typeof rank])) other = { kind };
  };
  for (const unit of units) {
    try {
      const found = await withUnit(link, unit.id, async (gatt): Promise<Found | null> => {
        const info = await readPairing(gatt);
        if (info === 'update') { note('update'); return null; }
        if (info.state === 'owned') {
          const answer = mine ? await authenticate(gatt, mine) : 'wrong_code';
          if (answer === 'ok') return { kind: 'mine', unit };
          // A lost answer is not proof that someone else owns it: ask again on the next pass.
          if (answer !== 'connection') note('owned');
          return null;
        }
        if (info.windowOpen) return { kind: 'ready', unit, secondsLeft: info.secondsLeft };
        note('waiting');
        return null;
      });
      if (found) return found;
    } catch {
      // Out of range or busy: the next pass tries again.
    }
  }
  return other;
}

/**
 * Claim an unowned unit with the setup code. If the answer is lost on the way back, one reconnect
 * with the owner secret settles whether the claim took.
 */
export async function claimUnit(
  link: BleLink,
  unitId: string,
  code: string,
  secret: string,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<ClaimResult> {
  const alreadyMine = async (gatt: PairingGatt) => (await authenticate(gatt, secret, wait)) === 'ok';
  try {
    const result = await withUnit(link, unitId, async (gatt): Promise<ClaimResult> => {
      const info = await readPairing(gatt);
      if (info === 'update') return 'update';
      if (info.state === 'owned') return (await alreadyMine(gatt)) ? 'paired' : 'owned';
      const answer = await writeAndRead(gatt, () => gatt.write('auth', { token: code, claim: true, owner_secret: secret, contract: 1 }), wait);
      return answer === 'ok' ? 'paired' : answer;
    });
    if (result !== 'connection') return result;
  } catch {
    // fall through to the check below
  }
  try {
    return (await withUnit(link, unitId, alreadyMine)) ? 'paired' : 'connection';
  } catch {
    return 'connection';
  }
}

/**
 * Claim and keep the result. As the contract requires, the owner secret (and the Wi-Fi password)
 * are in SecureStore BEFORE the claim is written, so a claim whose answer we never hear is not
 * lost. Call only while the running link is held.
 */
export async function pairUnit(
  link: BleLink,
  unit: BleUnit,
  label: UnitLabel,
  wait: (ms: number) => Promise<void> = sleep,
): Promise<ClaimResult> {
  const { piToken, wifi } = useSecure.getState();
  const paired = !!piToken && !!useSettings.getState().bleName;
  const password = await deriveWifiPassword(label.code);
  // A secret left over from an unheard claim is tried again rather than replaced.
  const secret = piToken && !paired ? piToken : await newOwnerSecret();
  useSecure.getState().setWifi({ ssid: label.ssid ?? UNIT_BLE_NAME, password });
  useSecure.getState().setPiToken(secret);
  const result = await claimUnit(link, unit.id, label.code, secret, wait);
  if (result === 'paired') {
    useSettings.getState().set({
      bleName: label.bleName ?? unit.name,
      bleDeviceId: unit.id,
      baseUrl: label.baseUrl || DEFAULT_BASE_URL,
      demo: false,
    });
  } else if (result !== 'connection' || paired) {
    // A definite refusal, or an existing pairing that must not be overwritten by a doubt.
    useSecure.getState().setPiToken(piToken);
    useSecure.getState().setWifi(wifi);
  }
  return result;
}

/**
 * Remove this phone's pairing and nothing on the unit. Use it after the owner has held the unit's
 * button for 10 seconds (lost phone, or a unit that belongs to an old install).
 */
export function clearPairing() {
  useSettings.getState().set({ bleName: null, bleDeviceId: null });
  useSecure.getState().setPiToken(null);
  useSecure.getState().setWifi(null);
}

export type ForgetResult = 'forgotten' | 'unreachable' | 'refused';

/**
 * The owner forgets the unit. The phone's secrets are only removed once the unit confirms, so a
 * unit is never left owned by a secret nobody holds.
 */
export async function forgetUnit(link: BleLink, wait: (ms: number) => Promise<void> = sleep): Promise<ForgetResult> {
  const token = useSecure.getState().piToken;
  const { bleDeviceId } = useSettings.getState();
  if (!token) return 'refused';
  const release = holdBleLink();
  try {
    const id = bleDeviceId ?? (await link.scan(UNIT_BLE_NAME))[0]?.id;
    if (!id) return 'unreachable';
    const result = await withUnit(link, id, async (gatt): Promise<ForgetResult> => {
      const auth = await authenticate(gatt, token, wait);
      if (auth !== 'ok') return auth === 'connection' ? 'unreachable' : 'refused';
      const previous = obj(await gatt.read('auth'));
      if (typeof previous?.seq !== 'number' || previous.ok !== true) return 'unreachable';
      const done = await writeAndRead(gatt, () => gatt.write('command', { cmd: 'forget_owner' }), wait, previous.seq + 1);
      if (done !== 'ok') return done === 'connection' ? 'unreachable' : 'refused';
      const pairing = await readPairing(gatt);
      return pairing !== 'update' && pairing.state === 'unowned' ? 'forgotten' : 'unreachable';
    });
    if (result === 'forgotten') clearPairing();
    return result;
  } catch {
    return 'unreachable';
  } finally {
    release();
  }
}
