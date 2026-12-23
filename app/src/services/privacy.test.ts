import { forgetUnit } from '@/pi/pairing';
import { useSettings } from '@/state/settings';
import { db } from '@/state/db';
import { getPendingDeletion, useSecure } from '@/state/secure';

import { deleteEverything, retryCloudDeletion } from './privacy';
import { clearSos } from './sos-controller';

const mockStore = new Map<string, string>();
jest.mock('expo-secure-store', () => ({
  getItem: (k: string) => mockStore.get(k) ?? null,
  setItem: (k: string, v: string) => mockStore.set(k, v),
  deleteItemAsync: jest.fn(async (k: string) => { mockStore.delete(k); }),
}));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('./clips-files', () => ({ removeClipFiles: jest.fn(), removeExport: jest.fn() }));
jest.mock('./sos-cloud', () => ({ resetCloudJobs: jest.fn() }));
const mockSos = { protected: true, rows: [] as { stage: string }[] };
jest.mock('./sos-controller', () => ({
  snapshots: () => mockSos.rows,
  active: (r: { stage: string }) => r.stage === 'COUNTDOWN',
  clearSos: jest.fn(() => true),
}));
jest.mock('./trips-data', () => ({ sosProtected: () => mockSos.protected }));
jest.mock('@/pi/pairing', () => ({ forgetUnit: jest.fn(async () => 'forgotten') }));
jest.mock('@/pi/ble', () => ({ getBleLink: jest.fn() }));

let tripId = 0;
const install = { id: 'install', secret: 's', url: 'https://cloud.test' };
const down = { fetch: jest.fn(async () => { throw new Error('offline'); }) as unknown as typeof fetch };
const up = { fetch: jest.fn(async () => ({ status: 204, json: async () => null })) as unknown as typeof fetch };

beforeEach(() => {
  mockStore.clear();
  useSettings.getState().reset();
  jest.mocked(clearSos).mockClear();
  jest.mocked(forgetUnit).mockClear();
  mockSos.protected = true;
  mockSos.rows = [];
  db.wipe();
  useSecure.getState().setContacts([{ id: 'a', name: 'Sara', phone: '+201000000001' }]);
  tripId = db.startTrip(1, false);
});

it('deletes nothing while an SOS runs, or when its state cannot be read', async () => {
  mockSos.rows = [{ stage: 'COUNTDOWN' }];
  await expect(deleteEverything()).resolves.toEqual({ state: 'blocked' });
  mockSos.rows = [];
  mockSos.protected = false;
  await expect(deleteEverything()).resolves.toEqual({ state: 'blocked' });
  expect(db.getTrip(tripId)).not.toBeNull();
  expect(useSecure.getState().contacts).toHaveLength(1);
});

it('deletes the phone data and keeps an unreached cloud deletion to retry', async () => {
  mockStore.set('sahi.cloud_install', JSON.stringify(install));
  const result = await deleteEverything(down);
  expect(db.getTrip(tripId)).toBeNull();
  expect(useSecure.getState().contacts).toEqual([]);
  expect(result).toEqual({ state: 'done', cloudPending: true, unitKept: false });
  expect(getPendingDeletion()).toEqual([install]);
  await expect(retryCloudDeletion(up)).resolves.toBe(true);
  expect(getPendingDeletion()).toEqual([]);
});

it('honors the native deletion veto even after dispatch and leaves Pi ownership alone', async () => {
  useSettings.getState().set({ bleName: 'paired', demo: false });
  mockSos.rows = [{ stage: 'DISPATCHED' }];
  jest.mocked(clearSos).mockReturnValueOnce(false);
  await expect(deleteEverything()).resolves.toEqual({ state: 'blocked' });
  expect(clearSos).toHaveBeenCalledTimes(1);
  expect(forgetUnit).not.toHaveBeenCalled();
  expect(db.getTrip(tripId)).not.toBeNull();
  expect(useSecure.getState().contacts).toHaveLength(1);
});

it('deletes the phone while leaving Forget unit to its separate action', async () => {
  useSettings.getState().set({ bleName: 'paired', demo: false });
  await expect(deleteEverything()).resolves.toEqual({ state: 'done', cloudPending: false, unitKept: true });
  expect(forgetUnit).not.toHaveBeenCalled();
  expect(db.getTrip(tripId)).toBeNull();
});
