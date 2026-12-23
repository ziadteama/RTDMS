/**
 * The driver's side of emergency contacts (FR-SOS-8, FR-CON-2, FR-ACC-3). Names and numbers stay in
 * SecureStore; role, state and on/off are in the database under the opaque id. Only active
 * contacts are ever sent an SOS; the cloud is told which are switched off.
 */
import { db } from '@/state/db';
import type { ContactInfo } from '@/state/db-api';
import { getSharedPhone, setSharedPhone, useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { kv } from '@/state/storage';

import { normalizeE164 } from './phone';
import { relay, type SosClient } from './relay/client';
import { syncRelayContacts } from './relay/contacts';
import type { CloudContact } from './relay/types';

export const MAX_CONTACTS = 5;
/** Set while the cloud may still hold an older list, so the next start sends it again. */
const DIRTY = 'sahi.contacts-dirty';

export function contactInfo(id: string): ContactInfo {
  const info = db.contact(id) ?? { id, role: 'sms', active: true, enrolment: 'unknown', lastTest: null };
  return { ...info, active: useSecure.getState().contacts.find((c) => c.id === id)?.active ?? info.active };
}

/** A storage fault must never drop a contact from an SOS, so an unreadable flag counts as on. */
export function activeContacts(all: Contact[] = useSecure.getState().contacts): Contact[] {
  return all.filter((c) => (c.active ?? legacyActive(c.id)) !== false);
}

function legacyActive(id: string): boolean | undefined {
  try { return db.contact(id)?.active ?? true; }
  catch { return undefined; }
}

/** Migrate readable flags from older installs when the contact list is loaded for an SOS. */
export function sosContacts(): Contact[] | null {
  const { reloadContacts, setContacts } = useSecure.getState();
  const saved = reloadContacts();
  if (saved === null) return null;
  const contacts = saved.map((c) => c.active !== undefined ? c : { ...c, active: legacyActive(c.id) });
  if (contacts.some((c, index) => c.active !== saved[index]?.active)) {
    try { setContacts(contacts); } catch { /* The known flags still apply to this SOS. */ }
  }
  return contacts.filter((c) => c.active !== false);
}

/** Switching off or removing this one would leave nobody to get an SOS. */
export function isLastActive(id: string): boolean {
  const on = activeContacts();
  return on.length === 1 && on[0]!.id === id;
}

const ENROLMENT: Record<CloudContact['status'], ContactInfo['enrolment']> = {
  invited: 'invited', accepted: 'enrolled', declined: 'declined', opted_out: 'optedOut', invalid: 'unknown',
};

export type SyncResult = 'ok' | 'unavailable' | 'failed';

// Invite codes by contact id. Memory only: never stored, never logged.
const codes = new Map<string, { code: string; phone: string; expiresAt: number }>();

function remember(contact: Contact, row: CloudContact): void {
  const expiresAt = Date.parse(row.invite_expires_at ?? '');
  if (row.invite_code && expiresAt) codes.set(contact.id, { code: row.invite_code, phone: contact.phone, expiresAt });
  else if (row.status !== 'invited') codes.delete(contact.id);
}

function codeFor(contact: Contact): string | null {
  const held = codes.get(contact.id);
  return held && held.phone === contact.phone && held.expiresAt > Date.now() ? held.code : null;
}

// One list at a time: an invite code comes back only once, and a late older answer must not undo a newer one.
let queue: Promise<unknown> = Promise.resolve();

/** Mirrors the contacts, switched off ones included, to the cloud. Sends no text. */
export function syncContacts(client: SosClient = relay): Promise<SyncResult> {
  const next = queue.then(() => mirror(client));
  queue = next.catch(() => {});
  return next;
}

async function mirror(client: SosClient): Promise<SyncResult> {
  if (!client.configured()) return 'unavailable';
  // An unreadable list is never sent as "no contacts": that would end everyone's app access.
  if (!sosContacts()) return 'failed';
  const all = useSecure.getState().contacts;
  if (!all.length && !client.registered()) return 'ok';
  const on = activeContacts(all);
  const sending = all.map((c) => ({ ...c, active: on.includes(c) }));
  let remote: CloudContact[] | null = null;
  void kv.setItem(DIRTY, '1');
  const shared = getSharedPhone();
  const watched: SosClient = { ...client, syncContacts: async (name, list) =>
    (remote = await client.syncContacts(name, list, ...(shared ? [shared.phone] as const : []))) };
  const synced = await syncRelayContacts(useSettings.getState().driverName ?? 'Driver', sending, watched);
  const answer = remote as CloudContact[] | null;
  // The service answers in the order sent.
  const rows = new Map(sending.flatMap((c, i) => {
    const row = answer?.[i];
    return row && row.phone_last4 === normalizeE164(c.phone).slice(-4) && row.name === c.name.slice(0, 60).trim()
      ? [[c.id, row] as const] : [];
  }));
  // Merge into what is saved now: the driver may have edited while this was in flight.
  const { contacts, setContacts } = useSecure.getState();
  setContacts(contacts.map((c) => {
    const s = synced.find((x) => x.id === c.id);
    const row = rows.get(c.id);
    return s ? { ...c, relayStatus: s.relayStatus, ...(row ? { cloudId: row.id } : {}) } : c;
  }));
  if (!answer) return 'failed';
  for (const c of sending) {
    const row = rows.get(c.id);
    if (!row) continue;
    remember(c, row);
    db.saveContact({ ...contactInfo(c.id), role: row.has_app ? 'smsAndApp' : 'sms', enrolment: ENROLMENT[row.status] });
  }
  void kv.removeItem(DIRTY);
  return 'ok';
}

/** Calls the cloud about one contact, sending the list first if the service's id is unknown or stale. */
async function onCloudContact<T extends { status: number }>(
  id: string, client: SosClient, call: (cloudId: string) => Promise<T | null>,
): Promise<T | null> {
  const cloudId = () => useSecure.getState().contacts.find((c) => c.id === id)?.cloudId;
  const known = cloudId();
  const first = known ? await call(known) : null;
  if (known && first?.status !== 404) return first;
  await syncContacts(client).catch(() => {});
  const found = cloudId();
  return found ? call(found) : null;
}

export type Invitation = { code: string } | { problem: 'unavailable' | 'offline' | 'wait' | 'joined' | 'off' };

/**
 * The code to text to a contact. Only ever called from the driver's tap: it is what brings back
 * someone who declined, opted out or was removed from app alerts. `again` always makes a new one.
 */
export async function inviteCode(contact: Contact, again: boolean, client: SosClient = relay): Promise<Invitation> {
  if (!client.configured()) return { problem: 'unavailable' };
  if (!activeContacts([contact]).length) return { problem: 'off' };
  if (!again) {
    if (!codeFor(contact)) await syncContacts(client).catch(() => {});
    const code = codeFor(contact);
    if (code) return { code };
  }
  const res = await onCloudContact(contact.id, client, client.invite).catch(() => null);
  if (res?.status === 429) return { problem: 'wait' };
  if (res?.status === 409) {
    void syncContacts(client).catch(() => {});
    return { problem: 'joined' };
  }
  if (!res?.contact?.invite_code) return { problem: 'offline' };
  remember(contact, res.contact);
  db.saveContact({ ...contactInfo(contact.id), role: 'sms', enrolment: 'invited' });
  return { code: res.contact.invite_code };
}

/** Share (or with null, stop sharing) the driver's number with contacts. */
export function shareDriverPhone(phone: string | null, client: SosClient = relay): Promise<SyncResult> {
  setSharedPhone(phone);
  void kv.setItem(DIRTY, '1');
  return syncContacts(client).catch(() => 'failed' as const);
}

export async function syncContactsIfNeeded(client: SosClient = relay): Promise<void> {
  if (sosContacts() === null) return;
  const unsent = useSecure.getState().contacts.some((c) => c.relayStatus === 'failed' || !c.relayStatus);
  if (unsent || kv.getItem(DIRTY)) await syncContacts(client).catch(() => {});
}

export function saveContact(contact: Contact, active: boolean): void {
  const { reloadContacts, setContacts } = useSecure.getState();
  const contacts = reloadContacts();
  if (!contacts) throw new Error("Contacts unavailable");
  const old = contacts.find((c) => c.id === contact.id);
  const sameNumber = old?.phone === contact.phone;
  const saved = { ...(sameNumber ? { cloudId: old!.cloudId } : {}), ...contact, active };
  setContacts(old ? contacts.map((c) => (c.id === contact.id ? saved : c)) : [...contacts, saved]);
  // A new number is a new person for the cloud and for the test message.
  const info = sameNumber ? contactInfo(contact.id) : { id: contact.id, role: 'sms' as const, enrolment: 'unknown' as const, lastTest: null };
  db.saveContact({ ...info, active });
  void kv.setItem(DIRTY, '1');
}

export function removeContact(id: string): void {
  const { reloadContacts, setContacts } = useSecure.getState();
  const contacts = reloadContacts();
  if (!contacts) throw new Error("Contacts unavailable");
  setContacts(contacts.filter((c) => c.id !== id));
  db.deleteContact(id);
  codes.delete(id);
  void kv.setItem(DIRTY, '1');
}

/** Ends app alerts for one contact. Done only once the service confirms; texts are unaffected. */
export async function revokeApp(id: string, client: SosClient = relay): Promise<SyncResult> {
  if (!client.configured()) return 'unavailable';
  const res = await onCloudContact(id, client, client.revoke).catch(() => null);
  if (res?.status !== 200) return 'failed';
  codes.delete(id);
  db.saveContact({ ...contactInfo(id), role: 'sms', enrolment: 'unknown' });
  return 'ok';
}

/** The SMS alphabet is Latin only: anything else is dropped from the driver's name. */
export const hasUnsendableLetters = (name: string) =>
  /[^A-Za-z0-9 .'-]/.test(name.normalize('NFD').replace(/\p{M}+/gu, ''));
