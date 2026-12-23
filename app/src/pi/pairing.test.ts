import { createHash, createHmac, randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import Ajv2020 from 'ajv/dist/2020';

import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { FakeBleLink } from './ble/fake-link';
import type { PairingGatt } from './ble/types';
import { claimUnit, forgetUnit, lookForUnit, pairUnit, readPairing } from './pairing';
import { deriveWifiPassword, newOwnerSecret, normalizeSetupCode, parseUnitLabel, type UnitLabel } from './pairing-code';

jest.mock('expo-sqlite/kv-store', () => ({
  Storage: { getItemSync: jest.fn(() => null), setItemSync: jest.fn(), removeItemSync: jest.fn(), clearSync: jest.fn() },
}));
jest.mock('expo-secure-store', () => ({ getItem: jest.fn(() => null), setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-crypto', () => ({
  CryptoDigestAlgorithm: { SHA256: 'SHA-256' },
  digest: async (_: string, data: Uint8Array) => Uint8Array.from(require('node:crypto').createHash('sha256').update(data).digest()).buffer,
  getRandomBytesAsync: async (n: number) => Uint8Array.from(require('node:crypto').randomBytes(n)),
  randomUUID: () => 'id',
}));

const dir = resolve(__dirname, '../../../contracts/pi-link');
const json = (p: string) => JSON.parse(readFileSync(resolve(dir, p), 'utf8'));
const ajv = new Ajv2020();
const valid = Object.fromEntries(['auth', 'command', 'pairing', 'auth_result'].map((n) => [n, ajv.compile(json(`schemas/${n}.schema.json`))]));
const CODE = 'ABCD2345EFGH6789';
const now = async () => {};
const label: UnitLabel = { code: CODE, ssid: null, baseUrl: 'http://10.42.0.1:8080', bleName: null };
const unit = { id: 'u1', name: 'RTDMS-Pi', rssi: -50 };

/** A contract 1.8 unit, behaving as pi/src/rtdms_pi/ownership.py does. */
class Unit {
  owner: string | null = null;
  window = true;
  wrong = 0;
  old = false;
  dropAnswers = 0;
  refuseForget = false;
  dropForgetWrite = false;
  keepOwner = false;
  result: Record<string, unknown> = { seq: 0, ok: false };
  writes: { char: string; body: Record<string, unknown> }[] = [];
  private session = false;

  gatt = (): PairingGatt => {
    this.session = false;
    return {
      read: async (char) => {
        if (char === 'pairing') {
          if (this.old) throw Object.assign(new Error('no characteristic'), { errorCode: 404 });
          const v = { contract: 1, state: this.owner ? 'owned' : 'unowned', window_open: this.window, seconds_left: this.window ? 42 : 0 };
          expect(valid.pairing!(v)).toBe(true);
          return v;
        }
        if (this.dropAnswers > 0) {
          this.dropAnswers -= 1;
          throw new Error('link lost');
        }
        expect(valid.auth_result!(this.result)).toBe(true);
        return this.result;
      },
      write: async (char, body) => {
        const b = body as Record<string, unknown>;
        this.writes.push({ char, body: b });
        expect(valid[char]!(b)).toBe(true);
        if (char === 'command') {
          if (this.dropForgetWrite) throw new Error('command did not reach unit');
          const ok = this.session && !this.refuseForget;
          if (ok && !this.keepOwner) this.owner = null;
          this.result = ok ? { seq: 2, ok: true } : { seq: 2, ok: false, reason: 'bad_request' };
          return;
        }
        if (b.claim) {
          const reason = this.owner ? 'owned' : this.wrong >= 5 ? 'rate_limited' : !this.window ? 'window_closed' : b.token !== CODE ? 'wrong_code' : null;
          if (reason === 'wrong_code') this.wrong += 1;
          if (!reason) {
            this.owner = b.owner_secret as string;
            this.window = false;
            this.session = true;
          }
          this.result = reason ? { seq: 1, ok: false, reason } : { seq: 1, ok: true };
          return;
        }
        this.session = this.owner === b.token;
        this.result = this.session ? { seq: 1, ok: true } : { seq: 1, ok: false, reason: 'wrong_code' };
        if (!this.session) throw new Error('ATT not authorized');
      },
      close: async () => {},
    };
  };
}

let device: Unit;
let link: FakeBleLink;

beforeEach(() => {
  device = new Unit();
  link = new FakeBleLink();
  link.handlers.open = () => device.gatt();
  useSettings.getState().reset();
  useSecure.getState().wipe();
});

describe('setup code and owner secret', () => {
  it('derives the Wi-Fi password of the contract test vector', async () => {
    const vector = json('fixtures/wifi_psk.json');
    expect(normalizeSetupCode(vector.typed)).toBe(vector.setup_code);
    expect(await deriveWifiPassword(vector.setup_code)).toBe(vector.psk);
    const mac = createHmac('sha256', vector.setup_code).update(vector.label).digest('base64url');
    expect(vector.psk).toBe(mac.slice(0, 24));
    expect(createHash('sha256').update(randomBytes(1)).digest()).toHaveLength(32);
  });

  it('accepts only the 16 character alphabet, ignoring case and dashes', () => {
    expect(normalizeSetupCode('abcd-2345-efgh-6789')).toBe(CODE);
    for (const bad of ['ABCD2345EFGH678', 'ABCD2345EFGH678O', 'ABCD2345EFGH6780X']) expect(normalizeSetupCode(bad)).toBeNull();
  });

  it('makes a secret the contract accepts, different every time', async () => {
    const a = await newOwnerSecret();
    expect(a).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(await newOwnerSecret()).not.toBe(a);
  });

  it('reads the unit label and rejects anything else', () => {
    const qr = `WIFI:T:WPA;S:RTDMS-Pi;P:x;U:http://10.42.0.1:8080;B:RTDMS-Pi;K:${CODE};V:1;;`;
    expect(parseUnitLabel(qr, 'http://d')).toEqual({ code: CODE, ssid: 'RTDMS-Pi', baseUrl: 'http://10.42.0.1:8080', bleName: 'RTDMS-Pi' });
    expect(parseUnitLabel('https://example.com', 'http://d')).toBeNull();
  });
});

describe('pairing', () => {
  it('claims, stores the secret before writing it, and saves the link settings', async () => {
    let storedAtWrite: string | null = null;
    link.handlers.open = () => {
      const gatt = device.gatt();
      return { ...gatt, write: async (c, b) => { storedAtWrite = useSecure.getState().piToken; await gatt.write(c, b); } };
    };
    expect(await pairUnit(link, unit, label, now)).toBe('paired');
    const secret = useSecure.getState().piToken!;
    expect(storedAtWrite).toBe(secret);
    expect(device.owner).toBe(secret);
    expect(useSettings.getState()).toMatchObject({ bleName: 'RTDMS-Pi', bleDeviceId: 'u1' });
    expect(useSecure.getState().wifi).toEqual({ ssid: 'RTDMS-Pi', password: await deriveWifiPassword(CODE) });
  });

  it.each([
    ['wrong_code', (u: Unit) => u, { ...label, code: 'AAAAAAAAAAAAAAAA' }],
    ['window_closed', (u: Unit) => { u.window = false; return u; }, label],
    ['owned', (u: Unit) => { u.owner = 'another_phone_secret_0123456789abcd'; return u; }, label],
    ['rate_limited', (u: Unit) => { u.wrong = 5; return u; }, label],
    ['update', (u: Unit) => { u.old = true; return u; }, label],
  ] as const)('reports %s and leaves nothing stored', async (reason, setup, used) => {
    setup(device);
    expect(await pairUnit(link, unit, used, now)).toBe(reason);
    expect(useSecure.getState().piToken).toBeNull();
    expect(useSecure.getState().wifi).toBeNull();
    expect(useSettings.getState().bleName).toBeNull();
  });

  it('keeps an existing pairing when another claim is refused', async () => {
    useSettings.getState().set({ bleName: 'RTDMS-Pi' });
    useSecure.getState().setPiToken('old_owner_secret_0123456789abcdef00');
    device.window = false;
    await pairUnit(link, unit, label, now);
    expect(useSecure.getState().piToken).toBe('old_owner_secret_0123456789abcdef00');
  });

  it('settles a lost answer with the owner secret', async () => {
    device.dropAnswers = 1;
    expect(await claimUnit(link, 'u1', CODE, 'a'.repeat(43), now)).toBe('paired');
    expect(device.writes.at(-1)!.body).toEqual({ token: 'a'.repeat(43), contract: 1 });
  });

  it('keeps the staged secret when the unit cannot be reached after the claim', async () => {
    device.dropAnswers = 2;
    expect(await pairUnit(link, unit, label, now)).toBe('connection');
    expect(useSecure.getState().piToken).toBe(device.owner);
    expect(await lookForUnit(link)).toEqual({ kind: 'mine', unit: expect.objectContaining({ name: 'RTDMS-Pi' }) });
  });

  it('tells an open window, a waiting unit, another owner and an old unit apart', async () => {
    expect((await lookForUnit(link)).kind).toBe('ready');
    device.window = false;
    expect((await lookForUnit(link)).kind).toBe('waiting');
    device.owner = 'x'.repeat(43);
    expect((await lookForUnit(link)).kind).toBe('owned');
    device.old = true;
    expect((await lookForUnit(link)).kind).toBe('update');
    link.nearby = [];
    expect((await lookForUnit(link)).kind).toBe('none');
  });

  it('treats an unreadable pairing state as a unit to update', async () => {
    expect(await readPairing({ read: async () => null, write: now, close: now })).toBe('update');
  });
});

describe('forgetUnit', () => {
  beforeEach(async () => {
    await pairUnit(link, unit, label, now);
  });

  it('clears the phone only after the unit confirms', async () => {
    expect(await forgetUnit(link, now)).toBe('forgotten');
    expect(device.writes.at(-1)).toEqual({ char: 'command', body: { cmd: 'forget_owner' } });
    expect(useSecure.getState().piToken).toBeNull();
    expect(useSettings.getState().bleName).toBeNull();
  });

  it('keeps the secret when a failed Forget write leaves the previous login result', async () => {
    device.dropForgetWrite = true;
    expect(await forgetUnit(link, now)).toBe('unreachable');
    expect(useSecure.getState().piToken).toBe(device.owner);
  });

  it('requires the unit to read unowned even after a fresh successful result', async () => {
    device.keepOwner = true;
    expect(await forgetUnit(link, now)).toBe('unreachable');
    expect(useSecure.getState().piToken).toBe(device.owner);
  });

  it('keeps the pairing when the unit refuses or cannot be reached', async () => {
    device.refuseForget = true;
    expect(await forgetUnit(link, now)).toBe('refused');
    link.handlers.open = undefined;
    expect(await forgetUnit(link, now)).toBe('unreachable');
    expect(useSecure.getState().piToken).toBe(device.owner);
  });
});
