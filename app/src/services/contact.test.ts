import { db } from '@/state/db';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { activeContacts, hasUnsendableLetters, isLastActive, removeContact, revokeApp, saveContact, syncContacts } from './contact';
import type { SosClient } from './relay/client';

jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));

const sara = { id: 'a', name: 'Sara', phone: '+201000000001' };
const omar = { id: 'b', name: 'Omar', phone: '+201000000002' };

const cloud = (answer: Awaited<ReturnType<SosClient['syncContacts']>> = []) => ({
  configured: () => true,
  registered: () => true,
  syncContacts: jest.fn(async () => answer),
}) as unknown as SosClient & { syncContacts: jest.Mock };

beforeEach(() => {
  db.wipe();
  useSettings.getState().reset();
  useSecure.getState().setContacts([sara, omar]);
});

it('keeps a switched-off contact out of the SOS and the cloud list', async () => {
  saveContact(omar, false);
  expect(activeContacts()).toEqual([sara]);
  expect(isLastActive('a')).toBe(true);
  expect(isLastActive('b')).toBe(false);
  const client = cloud();
  await syncContacts(client);
  expect(client.syncContacts).toHaveBeenCalledWith('Driver', [expect.objectContaining({ name: 'Sara' })]);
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

it('keeps app access shown when a revoke does not reach the service', async () => {
  db.saveContact({ id: 'a', role: 'smsAndApp', active: true, enrolment: 'enrolled', lastTest: null });
  const down = cloud();
  down.syncContacts.mockRejectedValue(new Error('offline'));
  await expect(revokeApp('a', down)).resolves.toBe('failed');
  expect(db.contact('a')?.role).toBe('smsAndApp');
  const up = cloud();
  await expect(revokeApp('a', up)).resolves.toBe('ok');
  expect(up.syncContacts.mock.calls[0]).toEqual(['Driver', [{ name: 'Omar', phone: omar.phone }]]);
  expect(db.contact('a')?.role).toBe('sms');
});

it('removes a contact and warns about letters an SMS cannot carry', () => {
  removeContact('b');
  expect(useSecure.getState().contacts).toEqual([sara]);
  expect(hasUnsendableLetters('Zoë O’Neil'.replace('’', "'"))).toBe(false);
  expect(hasUnsendableLetters('منى')).toBe(true);
});
