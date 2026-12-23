import { router } from 'expo-router';
import { Linking } from 'react-native';
import type { SosSnapshot } from '@modules/sahi-native';
import { db } from '@/state/db';
import { mirror, observeEmergencies, triggerSos } from './emergency';
import { incidentQueue } from './incident-delivery';

const mockRows: SosSnapshot[] = [];
const mockStart = jest.fn((input: { id: number; uuid: string }) => {
  mockRows.push({ ...input, kind: 'manual', contacts: [], trigger: 1, deadline: 10_001,
    remaining: 10_000, stage: 'COUNTDOWN', mirrored: false });
  return mockRows.at(-1)!;
});
jest.mock('./contact', () => ({ sosContacts: () => [] }));
jest.mock('./sos-controller', () => ({
  ...jest.requireActual<object>('./sos-controller'),
  startSos: (input: { id: number; uuid: string }) => mockStart(input),
}));
jest.mock('@modules/sahi-native', () => ({
  __esModule: true,
  default: {
    currentSos: () => JSON.stringify(mockRows),
    resumeSos: () => JSON.stringify(mockRows),
    cancel: jest.fn(),
  },
}));
jest.mock('expo-router', () => ({ router: { navigate: jest.fn(), push: jest.fn() } }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@/state/secure', () => ({}));
jest.mock('@/state/settings', () => ({ useSettings: { getState: () => ({ onboarded: true }) } }));
jest.mock('./alerts', () => ({}));
jest.mock('./trips', () => ({ currentTripId: () => null }));
jest.mock('./incident-delivery', () => ({
  incidentClientId: () => 'de123456-abcd-4000-8000-000000000000',
  incidentQueue: { enqueue: jest.fn(), flush: jest.fn() },
}));

test('cold start restores the active route and repairs a kill before the SQLite and clip writes', () => {
  const row: SosSnapshot = {
    uuid: 'original', id: 321, kind: 'crash', trigger: 1000, deadline: 31000,
    remaining: 900, stage: 'COUNTDOWN', mirrored: false,
    contacts: [{ id: 'a', name: '', phone: '', state: 'QUEUED' }],
  };
  mockRows.push(row);
  const open = jest.spyOn(Linking, 'openURL').mockClear();
  const stop = observeEmergencies();
  expect(router.navigate).toHaveBeenCalledWith({ pathname: '/sos', params: { incident: '321' } });
  expect(db.getIncident(321)?.outcome).toBe('pending');
  expect(incidentQueue.enqueue).toHaveBeenCalledWith(expect.objectContaining({ client_id: 'original', localId: 321 }));
  row.stage = 'DISPATCHED';
  row.mirrored = true;
  row.contacts[0]!.state = 'UNKNOWN';
  mirror(row);
  expect(db.getIncident(321)?.outcome).toBe('unknown');
  row.contacts[0]!.state = 'SENT';
  mirror(row);
  const save = jest.spyOn(db, 'saveIncident');
  mirror(row);
  expect(save).not.toHaveBeenCalled();
  expect(db.incidents()).toHaveLength(1);
  expect(db.getIncident(321)).toMatchObject({ smsSent: 1, outcome: 'sent' });
  expect(open).not.toHaveBeenCalled();
  stop();
  jest.restoreAllMocks();
});

test('commits the SOS before the first SQLite incident read and retries history independently', () => {
  jest.useFakeTimers();
  mockRows.length = 0;
  db.wipe();
  const read = jest.spyOn(db, 'getIncident').mockImplementationOnce(() => {
    expect(mockStart).toHaveBeenCalledTimes(1);
    throw new Error('storage busy');
  });
  try {
    const id = triggerSos('manual');
    expect(id).toBeGreaterThan(0);
    expect(read).toHaveBeenCalledTimes(1);
    expect(router.push).toHaveBeenCalledWith({ pathname: '/sos', params: { incident: String(id) } });
    expect(db.incidents()).toHaveLength(0);
    jest.advanceTimersByTime(5_000);
    expect(db.getIncident(id)).toMatchObject({ kind: 'manual', outcome: 'pending' });
    expect(mockStart).toHaveBeenCalledTimes(1);
  } finally { read.mockRestore(); jest.useRealTimers(); }
});
