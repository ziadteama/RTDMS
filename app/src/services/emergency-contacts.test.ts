import { db } from '@/state/db';
import { useSecure } from '@/state/secure';

import { triggerSos } from './emergency';

const mockStart = jest.fn((..._args: unknown[]): never => { throw new Error('stop after the contacts are handed over'); });
jest.mock('./sos-controller', () => ({ startSos: (input: unknown) => mockStart(input) }));
jest.mock('./sos-cloud', () => ({ startCloudSos: jest.fn() }));
jest.mock('./incident-delivery', () => ({ incidentClientId: () => 'uuid', incidentQueue: {} }));
jest.mock('./alerts', () => ({ speak: jest.fn() }));
jest.mock('./trips', () => ({ currentTripId: () => null }));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('expo-router', () => ({ router: {} }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));

it('hands only active contacts to the SOS', () => {
  useSecure.getState().setContacts([{ id: 'on', name: 'Sara', phone: '+201000000001' }, { id: 'off', name: 'Omar', phone: '+201000000002' }]);
  db.saveContact({ id: 'off', role: 'sms', active: false, enrolment: 'unknown', lastTest: null });
  triggerSos('manual');
  expect(mockStart).toHaveBeenCalledWith(expect.objectContaining({ contacts: [expect.objectContaining({ id: 'on' })] }));
});
