/**
 * The two pairing secrets of pi-link contract 1.8. The SETUP CODE is printed on the unit (QR field
 * `K`, or typed); the OWNER SECRET is made here and only ever sent to the unit while claiming it.
 * Neither is ever logged.
 */
import { CryptoDigestAlgorithm, digest, getRandomBytesAsync } from 'expo-crypto';

import { bytesToBase64 } from './ble/codec';
import { parseQr, type PairingInfo } from './parse';

const CODE = /^[A-HJ-NP-Z2-9]{16}$/;
const WIFI_LABEL = 'Sahi-WiFi-v1';

/** Dashes, spaces and case are ignored; anything else is not a setup code. */
export function normalizeSetupCode(text: string): string | null {
  const code = text.replace(/[\s-]/g, '').toUpperCase();
  return CODE.test(code) ? code : null;
}

const base64Url = (bytes: Uint8Array) => bytesToBase64(bytes).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
const ascii = (s: string) => Uint8Array.from(s, (c) => c.charCodeAt(0));

async function sha256(...parts: Uint8Array[]): Promise<Uint8Array> {
  const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  parts.reduce((at, p) => (all.set(p, at), at + p.length), 0);
  return new Uint8Array(await digest(CryptoDigestAlgorithm.SHA256, all));
}

/** HMAC-SHA256(key = setup code, message = "Sahi-WiFi-v1"), base64url, first 24 characters. */
export async function deriveWifiPassword(code: string): Promise<string> {
  const key = new Uint8Array(64);
  key.set(ascii(code));
  const inner = await sha256(key.map((b) => b ^ 0x36), ascii(WIFI_LABEL));
  return base64Url(await sha256(key.map((b) => b ^ 0x5c), inner)).slice(0, 24);
}

/** 32 random bytes as 43 URL-safe characters. */
export async function newOwnerSecret(): Promise<string> {
  return base64Url(await getRandomBytesAsync(32));
}

export type UnitLabel = Pick<PairingInfo, 'ssid' | 'baseUrl' | 'bleName'> & { code: string };

/** The QR on the unit's label, or null when it is not one. */
export function parseUnitLabel(text: string, defaultBaseUrl: string): UnitLabel | null {
  const info = parseQr(text, defaultBaseUrl);
  const code = info?.token ? normalizeSetupCode(info.token) : null;
  return info && code ? { code, ssid: info.ssid, baseUrl: info.baseUrl, bleName: info.bleName } : null;
}
