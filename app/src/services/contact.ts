/**
 * The driver's side of emergency contacts (FR-SOS-8, FR-CON-2, FR-ACC-3). Names and numbers stay in
 * SecureStore; role, state and on/off are in the database under the opaque id. Only active
 * contacts are ever texted or mirrored to the cloud.
 */
import { db } from '@/state/db';
import type { ContactInfo } from '@/state/db-api';
import { useSecure, type Contact } from '@/state/secure';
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

/** Mirrors the active contacts to the cloud; the service invites new numbers by text. */
export async function syncContacts(client: SosClient = relay): Promise<SyncResult> {
  if (!client.configured()) return 'unavailable';
  const sending = sosContacts();
  if (!sending) return 'failed';
  if (!sending.length && !client.registered()) return 'ok';
  let remote: CloudContact[] | null = null;
  void kv.setItem(DIRTY, '1');
  const watched: SosClient = { ...client, syncContacts: async (name, list) => (remote = await client.syncContacts(name, list)) };
  const synced = await syncRelayContacts(useSettings.getState().driverName ?? 'Driver', sending, watched);
  // Merge into what is saved now: the driver may have edited while this was in flight.
  const { contacts, setContacts } = useSecure.getState();
  setContacts(contacts.map((c) => {
    const s = synced.find((x) => x.id === c.id);
    return s ? { ...c, relayStatus: s.relayStatus } : c;
  }));
  const answer = remote as CloudContact[] | null;
  if (!answer) return 'failed';
  for (const c of sending) {
    const match = answer.find((r) => r.phone_last4 === normalizeE164(c.phone).slice(-4) && r.name === c.name.slice(0, 60).trim());
    if (match) db.saveContact({ ...contactInfo(c.id), role: match.has_app ? 'smsAndApp' : 'sms', enrolment: ENROLMENT[match.status] });
  }
  void kv.removeItem(DIRTY);
  return 'ok';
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
  const saved = { ...contact, active };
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
  void kv.setItem(DIRTY, '1');
}

/**
 * The service has no "revoke": leaving the contact out of the list ends their app access, and adding
 * them back keeps them a contact (with a new invitation). Done only once the service confirms.
 */
export async function revokeApp(id: string, client: SosClient = relay): Promise<SyncResult> {
  if (!client.configured()) return 'unavailable';
  const sending = sosContacts();
  if (!sending) return 'failed';
  const others = sending.filter((c) => c.id !== id).map(({ name, phone }) => ({ name, phone: normalizeE164(phone) }));
  void kv.setItem(DIRTY, '1');
  const removed = await client.syncContacts(useSettings.getState().driverName ?? 'Driver', others).catch(() => null);
  if (!removed) return 'failed';
  db.saveContact({ ...contactInfo(id), role: 'sms', enrolment: 'unknown' });
  await syncContacts(client);
  return 'ok';
}

/** The SMS alphabet is Latin only: anything else is dropped from the driver's name. */
export const hasUnsendableLetters = (name: string) =>
  /[^A-Za-z0-9 .'-]/.test(name.normalize('NFD').replace(/\p{M}+/gu, ''));
