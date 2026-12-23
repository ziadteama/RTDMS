import { useSettings } from '@/state/settings';

import {
  acceptInvite, acknowledge, contactApi, declineInvite, enterContactRole, normalizeCode, optOut, purgeExpired, pushTarget, refreshInbox, resetContact,
  startOver, useContact,
} from './contact-role';
import { DAY_MS, parseRequest } from './relay/contact-role';

jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('./push', () => ({ registerPush: jest.fn(async () => false) }));

const identity = { token: 't', expiresAt: Date.now() + DAY_MS, consented: true };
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

it('reads a code in any case, ignoring spaces and dashes, and refuses anything else', () => {
  expect(normalizeCode(' abcde-fgh23 ')).toBe('ABCDEFGH23');
  expect(normalizeCode('ABCDE–FGH 23')).toBe('ABCDEFGH23');
  for (const bad of ['', 'ABCDEFGH2', 'ABCDEFGH234', 'ABCDEFGH20', 'ABCDEFGHI2']) expect(normalizeCode(bad)).toBeNull();
});

it('records consent and the token only when the service links the invitation', async () => {
  useContact.setState({ invite: 'ABCDEFGH23' });
  const accept = jest.spyOn(contactApi, 'accept').mockImplementationOnce(answer(410))
    .mockImplementationOnce(answer(200, { token: 'me.secret', expires_at: new Date(identity.expiresAt).toISOString() }));
  await expect(acceptInvite()).resolves.toBe('expired');
  expect(useContact.getState().identity).toBeNull();
  await expect(acceptInvite()).resolves.toBe('accepted');
  // No sign-in yet: signed with this phone's install.
  expect(accept).toHaveBeenLastCalledWith('ABCDEFGH23', '');
  expect(useContact.getState()).toMatchObject({ identity: { token: 'me.secret', consented: true }, invite: '' });
});

it('tells the service refusals apart', async () => {
  useContact.setState({ invite: 'ABCDEFGH23' });
  const cases = [[404, 'wrong'], [409, 'otherNumber'], [410, 'expired'], [429, 'wait'], [500, 'offline']] as const;
  const accept = jest.spyOn(contactApi, 'accept');
  for (const [status, problem] of cases) {
    accept.mockImplementationOnce(answer(status));
    await expect(acceptInvite()).resolves.toBe(problem);
  }
  accept.mockImplementationOnce(async () => null);
  await expect(acceptInvite()).resolves.toBe('offline');
});

it('retries with the install when the stored token is dead', async () => {
  useContact.setState({ identity, invite: 'ABCDEFGH23' });
  const accept = jest.spyOn(contactApi, 'accept').mockImplementationOnce(answer(401))
    .mockImplementationOnce(answer(200, { token: 'new', expires_at: new Date(identity.expiresAt).toISOString() }));
  await expect(acceptInvite()).resolves.toBe('accepted');
  expect(accept.mock.calls.map((c) => c[1])).toEqual(['t', '']);
});

it('declines on the service, and says so only when it confirms', async () => {
  useContact.setState({ invite: 'ABCDEFGH23' });
  const decline = jest.spyOn(contactApi, 'decline').mockImplementationOnce(async () => null).mockImplementationOnce(answer(200, { status: 'declined' }));
  await expect(declineInvite()).resolves.toBe('offline');
  expect(useContact.getState().invite).toBe('ABCDEFGH23');
  await expect(declineInvite()).resolves.toBe('declined');
  expect(decline).toHaveBeenCalledTimes(2);
  expect(useContact.getState().identity).toBeNull();
});

it('drops the old registration only when asked to use another number', async () => {
  useContact.setState({ identity });
  jest.spyOn(contactApi, 'leave').mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  await expect(startOver()).resolves.toBe(false);
  expect(useContact.getState().identity).not.toBeNull();
  await expect(startOver()).resolves.toBe(true);
  expect(useContact.getState().identity).toBeNull();
});

it('opens a tapped alert on the inbox, or on the code screen after the sign-in died', () => {
  expect(pushTarget()).toBeNull();
  useContact.setState({ identity });
  expect(pushTarget()).toBe('/contact/inbox');
  useContact.setState({ identity: { ...identity, token: '' } });
  expect(pushTarget()).toBe('/contact/invite');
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

it('stays opted in until the service confirms opting out, and keeps its registration', async () => {
  useContact.setState({ identity });
  const out = jest.spyOn(contactApi, 'optOut').mockImplementationOnce(async () => null).mockImplementationOnce(answer(204));
  const leave = jest.spyOn(contactApi, 'leave');
  await expect(optOut()).resolves.toBe(false);
  expect(useContact.getState().identity).not.toBeNull();
  await expect(optOut()).resolves.toBe(true);
  expect(useContact.getState().identity).toBeNull();
  expect(out).toHaveBeenLastCalledWith('t');
  expect(leave).not.toHaveBeenCalled();
});
