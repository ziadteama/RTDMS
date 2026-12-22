import { useSettings } from '@/state/settings';

import {
  acceptInvite, acknowledge, contactApi, enterContactRole, optOut, purgeExpired, refreshInbox, resetContact, sendCode, useContact, verifyCode,
} from './contact-role';
import { DAY_MS, parseRequest } from './relay/contact-role';

jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('./push', () => ({ registerPush: jest.fn(async () => false) }));

const identity = { phone: '+201000000001', token: 't', expiresAt: Date.now() + DAY_MS, consented: true };
const body = (over = {}) => ({
  client_id: 'e1', kind: 'crash', status: 'active', driver_name: 'Mona', created_at: new Date().toISOString(),
  coordinates_expire_at: new Date(Date.now() + DAY_MS).toISOString(), location: { lat: 30, lon: 31, fix_at: 1 }, contacts: [], ...over,
});
const answer = (status: number, value: unknown = null) => async () => ({ status, body: value });

beforeEach(() => {
  jest.restoreAllMocks();
  resetContact();
  useSettings.getState().reset();
});

it('holds back a second code and tells a wrong one apart', async () => {
  const send = jest.spyOn(contactApi, 'sendCode').mockImplementation(answer(202));
  await expect(sendCode(identity.phone, 1000)).resolves.toBe('sent');
  await expect(sendCode(identity.phone, 2000)).resolves.toBe('wait');
  expect(send).toHaveBeenCalledTimes(1);
  jest.spyOn(contactApi, 'verify').mockImplementation(answer(401));
  await expect(verifyCode('000000')).resolves.toBe('wrong');
  expect(useContact.getState().identity).toBeNull();
});

it('records consent only when the service links the invitation', async () => {
  useContact.setState({ identity: { ...identity, consented: false }, invite: 'code' });
  jest.spyOn(contactApi, 'accept').mockImplementationOnce(answer(410)).mockImplementationOnce(answer(200));
  await expect(acceptInvite()).resolves.toBe('expired');
  expect(useContact.getState().identity?.consented).toBe(false);
  await expect(acceptInvite()).resolves.toBe('accepted');
  expect(useContact.getState().identity?.consented).toBe(true);
});

it('keeps a driver a driver when they also become a contact', () => {
  useSettings.getState().set({ role: 'driver', onboarded: true });
  enterContactRole();
  expect(useSettings.getState().role).toBe('both');
  useSettings.getState().reset();
  enterContactRole();
  expect(useSettings.getState()).toMatchObject({ role: 'contact', onboarded: true });
});

it('shows "I\'m on it" only after the server confirms', async () => {
  useContact.setState({ identity, requests: [parseRequest(body())!] });
  jest.spyOn(contactApi, 'acknowledge').mockImplementationOnce(async () => null).mockImplementationOnce(answer(201));
  await expect(acknowledge('e1')).resolves.toBe(false);
  expect(useContact.getState().requests[0]!.onIt).toBe(false);
  await expect(acknowledge('e1')).resolves.toBe(true);
  expect(useContact.getState().requests[0]!.onIt).toBe(true);
});

it('drops coordinates after 24 hours, whatever the service says', () => {
  const late = body({ coordinates_expire_at: new Date(Date.now() + 9 * DAY_MS).toISOString() });
  useContact.setState({ requests: [parseRequest(late)!] });
  purgeExpired(Date.now() + DAY_MS + 1000);
  expect(useContact.getState().requests[0]!.location).toBeNull();
});

it('learns what became of a request that left the inbox, and forgets on a refused token', async () => {
  useContact.setState({ identity, requests: [parseRequest(body())!] });
  jest.spyOn(contactApi, 'inbox').mockImplementationOnce(answer(200, { emergencies: [] })).mockImplementationOnce(answer(401));
  jest.spyOn(contactApi, 'get').mockImplementation(answer(200, body({ status: 'retracted', location: null })));
  await refreshInbox();
  expect(useContact.getState().requests[0]).toMatchObject({ status: 'retracted' });
  await refreshInbox();
  expect(useContact.getState()).toMatchObject({ requests: [], inbox: 'signedOut' });
});

it('stays opted in until the service confirms opting out', async () => {
  useContact.setState({ identity });
  jest.spyOn(contactApi, 'leave').mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  await expect(optOut()).resolves.toBe(false);
  expect(useContact.getState().identity).not.toBeNull();
  await expect(optOut()).resolves.toBe(true);
  expect(useContact.getState().identity).toBeNull();
});
