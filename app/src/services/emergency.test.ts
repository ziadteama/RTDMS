import { router } from 'expo-router';
import { Linking } from 'react-native';
import type { SosSnapshot } from '@modules/sahi-native';
import { db } from '@/state/db';
import { mirror, observeEmergencies } from './emergency';
import { incidentQueue } from './incident-delivery';

const mockRows: SosSnapshot[] = [];
jest.mock('@modules/sahi-native', () => ({
  __esModule: true,
  default: {
    currentSos: () => JSON.stringify(mockRows),
    resumeSos: () => JSON.stringify(mockRows),
    cancel: jest.fn(),
  },
}));
jest.mock('expo-router', () => ({ router: { navigate: jest.fn() } }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@/state/secure', () => ({}));
jest.mock('@/state/settings', () => ({ useSettings: { getState: () => ({ onboarded: true }) } }));
jest.mock('./alerts', () => ({}));
jest.mock('./trips', () => ({}));
jest.mock('./incident-delivery', () => ({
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
