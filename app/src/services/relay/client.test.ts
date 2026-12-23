import type { CloudInstall } from '@/state/secure';

import { createSosClient } from './client';
import { createCloudSession } from './session';

const URL = 'https://sos.example';
const EMERGENCY = {
  client_id: 'abc', status: 'active', contacts: [{
    contact_id: 'c1', phone_last4: '4567', sms: { state: 'sent' }, push: { state: 'queued' }, acknowledged: true,
    acknowledgements: [{ kind: 'on_my_way', at: '2026-12-22T15:35:00Z' }, { kind: 'bogus', at: 'x' }],
  }],
};

function setup(reply: (path: string, init: RequestInit) => { status: number; body?: unknown } | Promise<never>, saved: CloudInstall | null = null) {
  let install = saved;
  const calls: { path: string; init: RequestInit }[] = [];
  const fetch = jest.fn(async (input: unknown, init?: RequestInit) => {
    const path = String(input).replace(`${URL}/v2`, '');
    calls.push({ path, init: init! });
    const { status, body } = await reply(path, init!);
    return { status, json: async () => body } as Response;
  });
  const cloud = createCloudSession({ fetch, baseUrl: () => URL, store: { read: () => install, write: (v) => { install = v; } }, timeoutMs: 50 });
  return { cloud, client: createSosClient(cloud), calls, install: () => install };
}
const installed = { id: 'id-1', secret: 's1', url: URL };
const header = (init: RequestInit) => (init.headers as Record<string, string>).Authorization;

it('registers once, keeps the secret and sends it as id.secret', async () => {
  const { client, calls, install } = setup((path) => path === '/installs'
    ? { status: 201, body: { install_id: 'id-1', secret: 's1' } }
    : { status: 200, body: EMERGENCY });
  const [a, b] = await Promise.all([client.get('abc'), client.get('abc')]);
  expect(calls.filter((c) => c.path === '/installs')).toHaveLength(1);
  expect(install()).toEqual(installed);
  expect(header(calls.at(-1)!.init)).toBe('Bearer id-1.s1');
  expect(a?.emergency?.contacts[0]).toEqual({ contact_id: 'c1', phone_last4: '4567', sms: 'sent', push: 'queued',
    acknowledgements: [{ kind: 'on_my_way', at: '2026-12-22T15:35:00Z' }] });
  expect(b?.status).toBe(200);
});

it('uses client_id as given, and /retract for a retraction', async () => {
  const { client, calls } = setup(() => ({ status: 201, body: EMERGENCY }), installed);
  await client.create({ client_id: 'abc', kind: 'crash', t_event: 1, location: null, channels: ['push'] });
  await client.retract('abc');
  await client.cancel('abc');
  expect(calls.map((c) => c.path)).toEqual(['/emergencies', '/emergencies/abc/retract', '/emergencies/abc/cancel']);
  expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ client_id: 'abc', kind: 'crash', t_event: 1, location: null, channels: ['push'] });
});

it('registers again once when the service no longer knows the install', async () => {
  const { client, install } = setup((path, init) => path === '/installs'
    ? { status: 201, body: { install_id: 'id-2', secret: 's2' } }
    : header(init) === 'Bearer id-2.s2' ? { status: 200, body: EMERGENCY } : { status: 401 }, installed);
  expect((await client.get('abc'))?.status).toBe(200);
  expect(install()?.id).toBe('id-2');
});

it('gives null for an unreachable service and no emergency for bad data or errors', async () => {
  const down = setup(() => Promise.reject(new Error('offline')), installed);
  expect(await down.client.get('abc')).toBeNull();
  const bad = setup(() => ({ status: 200, body: { nope: 1 } }), installed);
  expect((await bad.client.get('abc'))?.emergency).toBeNull();
  const limited = setup(() => ({ status: 429, body: {} }), installed);
  expect(await limited.client.get('abc')).toEqual({ status: 429, emergency: null });
});

it('a contact token is used as is, without registering', async () => {
  const { cloud, calls } = setup(() => ({ status: 200, body: {} }));
  await cloud.request({ method: 'GET', path: '/inbox', token: 'me.token' });
  expect(calls.map((c) => c.path)).toEqual(['/inbox']);
  expect(header(calls[0]!.init)).toBe('Bearer me.token');
});

it('delete all reads the secret before a wipe can remove it', async () => {
  const { client, calls, install } = setup(() => ({ status: 204 }), installed);
  const removed = client.unregister();
  expect(calls).toHaveLength(1);
  expect(await removed).toBe(true);
  expect(install()).toBeNull();
});

it('does nothing without a configured service', async () => {
  const fetch = jest.fn();
  const client = createSosClient(createCloudSession({ fetch, baseUrl: () => null }));
  expect(await client.get('abc')).toBeNull();
  expect(await client.unregister()).toBe(false);
  expect(client.configured()).toBe(false);
  expect(fetch).not.toHaveBeenCalled();
});

it('checks the all-clear guard after install registration before posting a new SOS', async () => {
  let finish!: (response: Response) => void;
  const registration = new Promise<Response>((resolve) => { finish = resolve; });
  const fetch = jest.fn((_input: Parameters<typeof globalThis.fetch>[0]) => registration);
  const client = createSosClient(createCloudSession({
    fetch, baseUrl: () => URL, store: { read: () => null, write: jest.fn() },
  }));
  let cleared = false;
  const request = client.create({ client_id: 'abc', kind: 'crash', t_event: 1, location: null, channels: ['push'] },
    () => !cleared);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch.mock.calls[0]?.[0]).toBe(`${URL}/v2/installs`);
  cleared = true;
  finish({ status: 201, json: async () => ({ install_id: 'test', secret: 'test' }) } as Response);
  await expect(request).resolves.toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});
