import { randomUUID } from 'expo-crypto';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import { create } from 'zustand';

export type ContactRegisterStatus = 'pending' | 'ok' | 'opted_out' | 'invalid' | 'failed';
export type Contact = { id: string; name: string; phone: string; relayStatus?: ContactRegisterStatus };
export type WifiCredentials = { ssid: string; password: string };

const CONTACTS = 'sahi.contacts';
const WIFI = 'sahi.wifi';
const INSTALL_ID = 'sahi.install_id';
const PI_TOKEN = 'sahi.pi_token';
const CLOUD = 'sahi.cloud_install';

// Web has no keystore: localStorage keeps the UI checkable in a browser.
const read = (k: string): string | null => {
  if (Platform.OS === 'web') return globalThis.localStorage?.getItem(k) ?? null;
  const val = SecureStore.getItem(k);
  return typeof val === 'string' ? val : null;
};
const write = (k: string, v: string | null) => {
  if (Platform.OS === 'web') {
    if (v === null) globalThis.localStorage?.removeItem(k);
    else globalThis.localStorage?.setItem(k, v);
  } else if (v === null) void SecureStore.deleteItemAsync(k);
  else SecureStore.setItem(k, v);
};

function load<T>(k: string, fallback: T): T {
  try {
    const s = read(k);
    return s ? (JSON.parse(s) as T) : fallback;
  } catch {
    return fallback;
  }
}

type SecureState = {
  contacts: Contact[];
  wifi: WifiCredentials | null;
  /** BLE pairing token from the unit's QR (`K`). Secure store only; never logged. */
  piToken: string | null;
  setContacts: (c: Contact[]) => void;
  setWifi: (w: WifiCredentials | null) => void;
  setPiToken: (t: string | null) => void;
  wipe: () => void;
};

/** Emergency contacts and the Pi hotspot password: Android Keystore via expo-secure-store. */
export const useSecure = create<SecureState>((set) => ({
  contacts: load<Contact[]>(CONTACTS, []),
  wifi: load<WifiCredentials | null>(WIFI, null),
  piToken: load<string | null>(PI_TOKEN, null),
  setContacts: (contacts) => {
    write(CONTACTS, JSON.stringify(contacts));
    set({ contacts });
  },
  setWifi: (wifi) => {
    write(WIFI, wifi ? JSON.stringify(wifi) : null);
    set({ wifi });
  },
  setPiToken: (piToken) => {
    write(PI_TOKEN, piToken === null ? null : JSON.stringify(piToken));
    set({ piToken });
  },
  wipe: () => {
    write(CONTACTS, null);
    write(WIFI, null);
    write(INSTALL_ID, null);
    write(PI_TOKEN, null);
    write(CLOUD, null);
    set({ contacts: [], wifi: null, piToken: null });
  },
}));

/** FR-ACC-1: the cloud SOS install and its secret, bound to the service that issued it. Never logged. */
export type CloudInstall = { id: string; secret: string; url: string };
export const getCloudInstall = () => load<CloudInstall | null>(CLOUD, null);
export const setCloudInstall = (install: CloudInstall | null) => write(CLOUD, install && JSON.stringify(install));

/** Per-install random UUID v4, created on first run and stored in secure store. */
export function getInstallId(): string {
  const existing = read(INSTALL_ID);
  if (existing) return existing;
  const created = randomUUID();
  write(INSTALL_ID, created);
  return created;
}
