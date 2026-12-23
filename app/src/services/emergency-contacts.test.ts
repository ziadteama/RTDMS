import * as SecureStore from 'expo-secure-store';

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
jest.mock('expo-secure-store', () => ({ getItem: jest.fn((key: string) => {
  if (key === 'sahi.contacts') throw new Error('locked');
  return null;
}), setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));

it('retries a failed SecureStore read at each SOS until available and distinguishes it from empty', () => {
  triggerSos('manual');
  expect(mockStart).toHaveBeenLastCalledWith(expect.objectContaining({ contacts: [], contactsUnavailable: true }));
  jest.mocked(SecureStore.getItem).mockReturnValue(JSON.stringify([{ id: 'saved', name: 'A', phone: '+200000000001', active: true }]));
  triggerSos('manual');
  expect(mockStart).toHaveBeenLastCalledWith(expect.objectContaining({
    contacts: [expect.objectContaining({ id: 'saved' })], contactsUnavailable: false,
  }));
});

it('hands only active contacts to the SOS', () => {
  useSecure.getState().setContacts([{ id: 'on', name: 'Sara', phone: '+201000000001' }, { id: 'off', name: 'Omar', phone: '+201000000002' }]);
  db.saveContact({ id: 'off', role: 'sms', active: false, enrolment: 'unknown', lastTest: null });
  triggerSos('manual');
  expect(mockStart).toHaveBeenCalledWith(expect.objectContaining({ contacts: [expect.objectContaining({ id: 'on' })] }));
});

it('uses a committed off flag through a SQLite failure and treats an unreadable legacy flag as on', () => {
  useSecure.getState().setContacts([
    { id: 'off', name: 'A', phone: '+200000000001', active: false },
    { id: 'legacy', name: 'B', phone: '+200000000002' },
  ]);
  const read = jest.spyOn(db, 'contact').mockImplementation(() => { throw new Error('storage busy'); });
  try {
    triggerSos('manual');
    expect(mockStart).toHaveBeenLastCalledWith(expect.objectContaining({ contacts: [expect.objectContaining({ id: 'legacy' })] }));
  } finally { read.mockRestore(); }
});
