import type { Contact } from '@/state/secure';

import type { SosClient } from './client';
import { syncRelayContacts } from './contacts';

const contacts: Contact[] = [
  { id: '1', name: 'Mum', phone: '01001234567' },
  { id: '2', name: 'Dad', phone: '01009876543' },
];
const client = (over: Partial<SosClient>) => ({ configured: () => true, registered: () => true, ...over }) as SosClient;

it('normalizes numbers and maps the service states', async () => {
  const sync = jest.fn(async () => [
    { id: 'a', name: 'Mum', phone_last4: '4567', status: 'accepted' as const, has_app: true },
    { id: 'b', name: 'Dad', phone_last4: '6543', status: 'opted_out' as const, has_app: false },
  ]);
  const result = await syncRelayContacts('Driver', contacts, client({ syncContacts: sync }));
  expect(sync).toHaveBeenCalledWith('Driver', [
    expect.objectContaining({ phone: '+201001234567' }), expect.objectContaining({ phone: '+201009876543' }),
  ]);
  expect(result.map((c) => c.relayStatus)).toEqual(['ok', 'opted_out']);
});

it('keeps contacts, marked failed, when the service is unreachable', async () => {
  const result = await syncRelayContacts('Driver', contacts, client({ syncContacts: async () => null }));
  expect(result).toHaveLength(2);
  expect(result.every((c) => c.relayStatus === 'failed')).toBe(true);
});

it('changes nothing when the cloud path is not set up', async () => {
  const sync = jest.fn();
  await expect(syncRelayContacts('Driver', contacts, client({ configured: () => false, syncContacts: sync }))).resolves.toBe(contacts);
  expect(sync).not.toHaveBeenCalled();
});

it('clears the service list only for a registered install', async () => {
  const sync = jest.fn(async () => []);
  await syncRelayContacts('Driver', [], client({ registered: () => false, syncContacts: sync }));
  expect(sync).not.toHaveBeenCalled();
  await syncRelayContacts('Driver', [], client({ syncContacts: sync }));
  expect(sync).toHaveBeenCalledWith('Driver', []);
});
