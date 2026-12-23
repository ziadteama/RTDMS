import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import { create } from 'zustand';

export type ContactRegisterStatus = 'pending' | 'ok' | 'opted_out' | 'invalid' | 'failed';
export type Contact = {
  id: string; name: string; phone: string; active?: boolean; relayStatus?: ContactRegisterStatus; cloudId?: string;
};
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

function loadContacts(): Contact[] | null {
  try {
    const raw = read(CONTACTS);
    const value: unknown = raw === null ? [] : JSON.parse(raw);
    return Array.isArray(value) && value.every((c) => c && typeof c.id === 'string' &&
      typeof c.name === 'string' && typeof c.phone === 'string') ? value as Contact[] : null;
  } catch {
    return null;
  }
}

const initialContacts = loadContacts();

type SecureState = {
  contacts: Contact[];
  contactsUnavailable: boolean;
  reloadContacts: () => Contact[] | null;
  wifi: WifiCredentials | null;
  /** BLE pairing token from the unit's QR (`K`). Secure store only; never logged. */
  piToken: string | null;
  setContacts: (c: Contact[]) => void;
  setWifi: (w: WifiCredentials | null) => void;
  setPiToken: (t: string | null) => void;
  wipe: () => void;
};

/** Emergency contacts and the Pi hotspot password: Android Keystore via expo-secure-store. */
export const useSecure = create<SecureState>((set, get) => ({
  contacts: initialContacts ?? [],
  contactsUnavailable: initialContacts === null,
  reloadContacts: () => {
    if (!get().contactsUnavailable) return get().contacts;
    const contacts = loadContacts();
    if (contacts !== null) set({ contacts, contactsUnavailable: false });
    return contacts;
  },
  wifi: load<WifiCredentials | null>(WIFI, null),
  piToken: load<string | null>(PI_TOKEN, null),
  setContacts: (contacts) => {
    write(CONTACTS, JSON.stringify(contacts));
    set({ contacts, contactsUnavailable: false });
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
    write(CONTACT_CLOUD, null);
    write(CONTACT_ID, null);
    write(SHARED_PHONE, null);
    set({ contacts: [], contactsUnavailable: false, wifi: null, piToken: null });
  },
}));

/** FR-ACC-1: the cloud SOS install and its secret, bound to the service that issued it. Never logged. */
export type CloudInstall = { id: string; secret: string; url: string };
export const getCloudInstall = () => load<CloudInstall | null>(CLOUD, null);
export const setCloudInstall = (install: CloudInstall | null) => write(CLOUD, install && JSON.stringify(install));

// The contact role registers its own install, so leaving it can never touch the driver's one.
const CONTACT_CLOUD = 'sahi.contact_install';
const CONTACT_ID = 'sahi.contact_identity';
const PENDING = 'sahi.cloud_delete';
export const getContactInstall = () => load<CloudInstall | null>(CONTACT_CLOUD, null);
export const setContactInstall = (install: CloudInstall | null) => write(CONTACT_CLOUD, install && JSON.stringify(install));
/** FR-ACC-2: the contact sign-in. An empty token means "enter a new invite code"; consent is kept. */
export type ContactIdentity = { token: string; expiresAt: number; consented: boolean };
export const getContactIdentity = () => load<ContactIdentity | null>(CONTACT_ID, null);
export const setContactIdentity = (identity: ContactIdentity | null) => write(CONTACT_ID, identity && JSON.stringify(identity));
/** FR-CON-4: the number the driver chose to share. Null = stopped sharing (the cloud is told); unset = never shared. */
const SHARED_PHONE = 'sahi.shared_phone';
export const getSharedPhone = () => load<{ phone: string | null } | null>(SHARED_PHONE, null);
export const setSharedPhone = (phone: string | null) => write(SHARED_PHONE, JSON.stringify({ phone }));
/** FR-SET-3: installs still to be deleted from the cloud. Survives `wipe()` until the service confirms. */
export const getPendingDeletion = () => load<CloudInstall[]>(PENDING, []);
export const setPendingDeletion = (installs: CloudInstall[]) => write(PENDING, installs.length ? JSON.stringify(installs) : null);
