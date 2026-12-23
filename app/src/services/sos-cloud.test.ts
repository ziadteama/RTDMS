import type { SosContact, SosSnapshot } from '@modules/sahi-native';

import type { SosClient } from './relay/client';
import type { CloudEmergency } from './relay/types';
import { acknowledgement, clearCloudJob, cloudChannels, contactDelivery, CLOUD_SMS_LIMIT_MS, resetCloudJobs, syncCloud, useCloud } from './sos-cloud';

const mockRows: SosSnapshot[] = [];
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { currentSos: () => JSON.stringify(mockRows) } }));
jest.mock('@/state/storage', () => {
  const values = new Map<string, string>();
  return { kv: { getItem: (k: string) => values.get(k) ?? null, setItem: (k: string, v: string) => values.set(k, v), removeItem: (k: string) => values.delete(k) } };
});

const T = 1_800_000_000_000;
const contact = (state: SosContact['state'], over: Partial<SosContact> = {}): SosContact =>
  ({ id: 'a', name: 'A', phone: '+201000004567', state, tried: true, ...over });
const row = (contacts: SosContact[], over: Partial<SosSnapshot> = {}): SosSnapshot => ({ uuid: 'u1', id: 1, kind: 'crash', trigger: T,
  deadline: T, remaining: 0, stage: 'DISPATCHED', dispatchedAt: T, location: { lat: 30, lon: 31, at: T, accuracy: null }, contacts, ...over });
const status = (over: Partial<CloudEmergency['contacts'][number]> = {}): CloudEmergency => ({ client_id: 'u1', status: 'active', contacts: [{
  contact_id: 'c', phone_last4: '4567', sms: 'sent', push: 'sent', acknowledgements: [], ...over }] });

function fake(over: Partial<SosClient> = {}) {
  const result: SosClient['create'] = over.create ?? (async () => ({ status: 201, emergency: status() }));
  return {
    configured: () => true,
    get: jest.fn(async () => ({ status: 200, emergency: status() })),
    retract: jest.fn(async () => ({ status: 200, emergency: { ...status(), status: 'retracted' as const } })),
    syncContacts: jest.fn(async () => []),
    ...over,
    create: jest.fn(async (input, beforeSend) => beforeSend() ? result(input) : null),
  } as unknown as SosClient & Record<'create' | 'get' | 'retract' | 'syncContacts', jest.Mock>;
}
const set = (...rows: SosSnapshot[]) => mockRows.splice(0, mockRows.length, ...rows);
beforeEach(() => { set(); resetCloudJobs(); });

test('app alerts go alone once the phone SMS is confirmed; SMS joins only when it failed or stays unconfirmed', () => {
  expect(cloudChannels(row([contact('SENT')]), T)).toEqual(['push']);
  expect(cloudChannels(row([contact('SUBMITTING')]), T)).toBeNull();
  expect(cloudChannels(row([contact('SUBMITTING')]), T + CLOUD_SMS_LIMIT_MS)).toEqual(['sms', 'push']);
  expect(cloudChannels(row([contact('UNKNOWN')]), T + CLOUD_SMS_LIMIT_MS - 1)).toBeNull();
  expect(cloudChannels(row([contact('FAILED'), contact('SENT')]), T)).toEqual(['sms', 'push']);
  expect(cloudChannels(row([contact('QUEUED', { noSignal: true })]), T)).toBeNull();
});

test('posts once with the incident id and kind, then polls', async () => {
  const client = fake();
  set(row([contact('SENT')]));
  await syncCloud(T + 1000, client);
  expect(client.create).toHaveBeenCalledWith({ client_id: 'u1', kind: 'crash', t_event: T, channels: ['push'], location: { lat: 30, lon: 31, fix_at: T } }, expect.any(Function));
  expect(useCloud.getState().jobs[0]).toMatchObject({ state: 'posted', location: null });
  await syncCloud(T + 10_000, client);
  expect(client.create).toHaveBeenCalledTimes(1);
  expect(client.get).toHaveBeenCalledWith('u1');
});

test('an unreachable service is retried with the same channels, then given up after 30 minutes', async () => {
  const client = fake({ create: jest.fn(async () => null) });
  set(row([contact('FAILED')]));
  await syncCloud(T + 1000, client);
  set(row([contact('SENT')]));
  await syncCloud(T + 10_000, client);
  expect((client.create as jest.Mock).mock.calls.map(([x]) => x.channels)).toEqual([['sms', 'push'], ['sms', 'push']]);
  await syncCloud(T + 31 * 60_000, client);
  expect(useCloud.getState().jobs[0]).toMatchObject({ state: 'failed', location: null });
});

test('no recipients yet: contacts are synced and the SOS is tried again', async () => {
  const client = fake({ create: jest.fn(async () => ({ status: 422, emergency: null })) });
  set(row([contact('FAILED')]));
  await syncCloud(T + 1000, client);
  expect(client.syncContacts).toHaveBeenCalled();
  expect(useCloud.getState().jobs[0]?.state).toBe('waiting');
});

test('the all clear retracts what may have been sent, and only that', async () => {
  const client = fake();
  set(row([contact('SENT')]));
  await syncCloud(T + 1000, client);
  set(row([contact('SENT')], { cleared: true }));
  await syncCloud(T + 2000, client);
  await syncCloud(T + 9000, client);
  expect(client.retract).toHaveBeenCalledTimes(1);

  resetCloudJobs();
  const quiet = fake();
  set(row([contact('SUBMITTING')]));
  await syncCloud(T + 1000, quiet);
  set(row([contact('SENT')], { cleared: true }));
  await syncCloud(T + 2000, quiet);
  expect(quiet.create).not.toHaveBeenCalled();
  expect(quiet.retract).not.toHaveBeenCalled();
});

test('no request for demo, countdown, no contacts, stale or unconfigured', async () => {
  const client = fake();
  set(row([contact('SENT')], { demo: true }), row([contact('QUEUED')], { uuid: 'u2', stage: 'COUNTDOWN' }),
    row([], { uuid: 'u3' }), row([contact('SENT')], { uuid: 'u4', dispatchedAt: T - 31 * 60_000 }));
  await syncCloud(T, client);
  set(row([contact('SENT')]));
  await syncCloud(T, fake({ configured: () => false, create: client.create }));
  expect(client.create).not.toHaveBeenCalled();
});

test('delivery rows never claim more than the evidence', () => {
  const states = (r: SosSnapshot, over = {}) =>
    contactDelivery({ row: r, contact: r.contacts[0]!, cloud: true, optedOut: false, ...over }).map((d) => d.state);
  const failed = row([contact('FAILED')]);
  expect(states(failed, { cloud: false })).toEqual(['FAILED']);
  expect(states(failed)).toEqual(['FAILED', 'WAITING', 'QUEUED']);
  const job = { uuid: 'u1', kind: 'crash' as const, at: T, location: null, channels: ['sms' as const, 'push' as const],
    state: 'posted' as const, retract: 'no' as const, checkedAt: 0, status: status({ push: 'delivered' }) };
  expect(states(failed, { job })).toEqual(['FAILED', 'SENT', 'SENT']);
  expect(states(failed, { job: { ...job, status: status({ push: 'not_applicable' }) } })).toEqual(['FAILED', 'SENT', 'NOT_ENROLLED']);
  expect(states(failed, { job, optedOut: true })[2]).toBe('OPTED_OUT');
  expect(states(row([contact('QUEUED', { noSignal: true })]))).toEqual(['QUEUED', 'WAITING', 'QUEUED']);
  expect(states(row([contact('FAILED', { tried: false })], { cleared: true }), { cloud: false })).toEqual(['NOT_NEEDED']);
});

test('an acknowledgement is a person, matched only when unambiguous', () => {
  const job = { uuid: 'u1', kind: 'crash' as const, at: T, location: null, channels: ['push' as const], state: 'posted' as const,
    retract: 'no' as const, checkedAt: 0, status: status({ acknowledgements: [{ kind: 'seen', at: 'a' }, { kind: 'on_my_way', at: 'b' }] }) };
  const one = contact('SENT');
  expect(acknowledgement(job, one, [one])?.kind).toBe('on_my_way');
  expect(acknowledgement(job, one, [one, contact('SENT', { id: 'b' })])).toBeNull();
});

test('all clear suppresses a later create while an earlier cloud job is awaiting its response', async () => {
  let finish!: (result: Awaited<ReturnType<SosClient['create']>>) => void;
  const first = new Promise<Awaited<ReturnType<SosClient['create']>>>((resolve) => { finish = resolve; });
  const client = fake({ create: () => first });
  const a = row([contact('SENT')]);
  const b = row([contact('FAILED')], { id: 2, uuid: 'u2' });
  set(a, b);
  const syncing = syncCloud(T + 1000, client);
  expect(client.create).toHaveBeenCalledTimes(1);
  set(a, { ...b, cleared: true });
  clearCloudJob(b.uuid);
  expect(useCloud.getState().jobs.find((j) => j.uuid === b.uuid)?.state).toBe('skipped');
  finish({ status: 201, emergency: status() });
  await syncing;
  expect(client.create).toHaveBeenCalledTimes(1);
});

test('rechecks the native row before creating a later job even without a JS all-clear event', async () => {
  const b = row([contact('FAILED')], { id: 2, uuid: 'u2' });
  const a = row([contact('SENT')]);
  set(a, b);
  const client = fake({ create: async () => {
    set(a, { ...b, cleared: true });
    return { status: 201, emergency: status() };
  } });
  await syncCloud(T + 1000, client);
  expect(client.create).toHaveBeenCalledTimes(1);
});
