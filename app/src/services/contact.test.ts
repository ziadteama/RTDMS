import { db } from '@/state/db';
import { useSecure } from '@/state/secure';
import { kv } from '@/state/storage';
import { useSettings } from '@/state/settings';

import {
  activeContacts, hasUnsendableLetters, inviteCode, isLastActive, removeContact, revokeApp, saveContact, shareDriverPhone, syncContacts,
} from './contact';
import type { SosClient } from './relay/client';

jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItem: (k: string) => mockStore.get(k) ?? null,
  setItem: (k: string, v: string) => void mockStore.set(k, v),
  deleteItemAsync: async (k: string) => void mockStore.delete(k),
}));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));

const sara = { id: 'a', name: 'Sara', phone: '+201000000001' };
const omar = { id: 'b', name: 'Omar', phone: '+201000000002' };

const cloud = (answer: Awaited<ReturnType<SosClient['syncContacts']>> = []) => ({
  configured: () => true,
  registered: () => true,
  syncContacts: jest.fn(async () => answer),
}) as unknown as SosClient & { syncContacts: jest.Mock };

const row = (id: string, name: string, phone: string, over = {}) =>
  ({ id, name, phone_last4: phone.slice(-4), status: 'invited' as const, has_app: false, ...over });
const withCode = (code: string) => ({ invite_code: code, invite_expires_at: new Date(Date.now() + 60_000).toISOString() });

beforeEach(() => {
  mockStore.clear();
  db.wipe();
  useSettings.getState().reset();
  useSecure.getState().setContacts([sara, omar]);
});

it('tells the cloud a contact is switched off or on, and never texts them an SOS while off', async () => {
  saveContact(omar, false);
  expect(activeContacts()).toEqual([sara]);
  expect(isLastActive('a')).toBe(true);
  expect(isLastActive('b')).toBe(false);
  const client = cloud();
  await syncContacts(client);
  expect(client.syncContacts).toHaveBeenLastCalledWith('Driver', [
    expect.objectContaining({ name: 'Sara', active: true }), expect.objectContaining({ name: 'Omar', active: false }),
  ]);
  saveContact(omar, true);
  await syncContacts(client);
  expect(client.syncContacts).toHaveBeenLastCalledWith('Driver', expect.arrayContaining([expect.objectContaining({ name: 'Omar', active: true })]));
});

it('records app access only from what the service answers', async () => {
  const client = cloud([{ name: 'Sara', phone_last4: '0001', status: 'accepted', has_app: true }] as never);
  await expect(syncContacts(client)).resolves.toBe('ok');
  expect(db.contact('a')).toMatchObject({ role: 'smsAndApp', enrolment: 'enrolled' });
  expect(db.contact('b')?.role ?? 'sms').toBe('sms');
});

it('says when the service is not set up or cannot be reached', async () => {
  await expect(syncContacts({ ...cloud(), configured: () => false })).resolves.toBe('unavailable');
  const down = cloud();
  down.syncContacts.mockRejectedValue(new Error('offline'));
  await expect(syncContacts(down)).resolves.toBe('failed');
});

it('never sends an unreadable contact list to the cloud as an empty one', async () => {
  mockStore.set('sahi.contacts', '{broken');
  useSecure.setState({ contacts: [], contactsUnavailable: true });
  const client = cloud();
  await expect(syncContacts(client)).resolves.toBe('failed');
  expect(client.syncContacts).not.toHaveBeenCalled();
});

it('revokes by id without sending the list again, and keeps access shown until confirmed', async () => {
  useSecure.getState().setContacts([{ ...sara, cloudId: 'c-a' }, omar]);
  db.saveContact({ id: 'a', role: 'smsAndApp', active: true, enrolment: 'enrolled', lastTest: null });
  const revoke = jest.fn().mockResolvedValueOnce(null).mockResolvedValueOnce({ status: 200, contact: null });
  const client = { ...cloud(), revoke } as unknown as SosClient & { syncContacts: jest.Mock };
  await expect(revokeApp('a', client)).resolves.toBe('failed');
  expect(db.contact('a')?.role).toBe('smsAndApp');
  await expect(revokeApp('a', client)).resolves.toBe('ok');
  expect(revoke).toHaveBeenLastCalledWith('c-a');
  expect(client.syncContacts).not.toHaveBeenCalled();
  expect(db.contact('a')?.role).toBe('sms');
});

it('hands out the code from the sync once, without storing it, and a new one on send again', async () => {
  const client = cloud([row('c-a', 'Sara', sara.phone, withCode('AAAAAAAAAA')), row('c-b', 'Omar', omar.phone)]);
  const invite = jest.fn(async () => ({ status: 200, contact: row('c-a', 'Sara', sara.phone, withCode('BBBBBBBBBB')) }));
  Object.assign(client, { invite });
  const stored = jest.spyOn(kv, 'setItem');
  await expect(inviteCode(sara, false, client)).resolves.toEqual({ code: 'AAAAAAAAAA' });
  await expect(inviteCode(sara, false, client)).resolves.toEqual({ code: 'AAAAAAAAAA' });
  expect(invite).not.toHaveBeenCalled();
  await expect(inviteCode(sara, true, client)).resolves.toEqual({ code: 'BBBBBBBBBB' });
  expect(invite).toHaveBeenCalledWith('c-a');
  expect(JSON.stringify([...mockStore.values(), ...stored.mock.calls])).not.toMatch(/AAAAAAAAAA|BBBBBBBBBB/);
});

it('says why there is no code to send', async () => {
  const client = cloud([row('c-a', 'Sara', sara.phone)]);
  const invite = jest.fn().mockResolvedValueOnce({ status: 429 }).mockResolvedValueOnce({ status: 409 }).mockResolvedValueOnce(null);
  Object.assign(client, { invite });
  for (const problem of ['wait', 'joined', 'offline']) await expect(inviteCode(sara, true, client)).resolves.toEqual({ problem });
  saveContact(omar, false);
  await expect(inviteCode(omar, false, client)).resolves.toEqual({ problem: 'off' });
  await expect(inviteCode(sara, false, { ...client, configured: () => false })).resolves.toEqual({ problem: 'unavailable' });
});

it('shares the driver number only when chosen, and tells the cloud to delete it', async () => {
  const client = cloud();
  await syncContacts(client);
  expect(client.syncContacts.mock.calls[0]).toHaveLength(2);
  await shareDriverPhone('+201555555555', client);
  expect(client.syncContacts.mock.calls[1]![2]).toBe('+201555555555');
  await shareDriverPhone(null, client);
  expect(client.syncContacts.mock.calls[2]![2]).toBeNull();
});

it('removes a contact from the next list, and warns about letters an SMS cannot carry', async () => {
  removeContact('b');
  const client = cloud();
  await syncContacts(client);
  expect(client.syncContacts).toHaveBeenCalledWith('Driver', [expect.objectContaining({ name: 'Sara' })]);
  expect(useSecure.getState().contacts).toEqual([expect.objectContaining(sara)]);
  expect(hasUnsendableLetters('Zoë O’Neil'.replace('’', "'"))).toBe(false);
  expect(hasUnsendableLetters('منى')).toBe(true);
});
