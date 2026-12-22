import { db } from '@/state/db';
import { useSettings } from '@/state/settings';
import { EMPTY_SUMMARY } from '@/trips/model';

import { writeExport } from './clips-files';
import { clearSos, startSos } from './sos-controller';
import { applyRetention, deleteAllTrips, deleteTrip, exportData } from './trips-data';

jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('./clips-files', () => ({ removeClipFiles: jest.fn(), writeExport: jest.fn(() => 'file:///export.json') }));

const DAY = 86400_000;
const now = 1_800_000_000_000;

function trip(daysAgo: number) {
  const at = now - daysAgo * DAY;
  const id = db.startTrip(at, false);
  db.saveTrip(id, { endedAt: at + 1000, summary: EMPTY_SUMMARY });
  return id;
}
const clip = (incidentId: string, tripId: number | null, daysAgo: number) => db.saveClip({
  incidentId, tripId, kind: 'crash', eventTime: now - daysAgo * DAY, size: 8, downloaded: 8, path: `file:///${incidentId}`, state: 'downloaded', expiresAt: null,
});
const incident = (tripId: number, piId: string) => db.addIncident({
  tripId, t: now, kind: 'crash', gPeak: 5, lat: 30, lon: 31, piId, outcome: 'sent', checks: null, motion: [], clipPath: null, smsSent: 1, called: null,
});

beforeEach(() => { db.wipe(); clearSos(); useSettings.getState().reset(); });

test('keeps everything by default for trips, and 30 days for clip copies', () => {
  const old = trip(400);
  clip('c', old, 31);
  applyRetention(now);
  expect(db.getTrip(old)).not.toBeNull();
  expect(db.clips()[0]).toMatchObject({ state: 'unit', path: null, downloaded: 0 });
});

test('removes trips and clip copies past their age, never those of an active SOS', () => {
  useSettings.getState().set({ tripRetention: 30, clipRetention: 7 });
  const old = trip(40);
  const sos = trip(40);
  const recent = trip(2);
  clip('free', old, 40);
  clip('held', sos, 40);
  const id = incident(sos, 'held');
  startSos({ kind: 'manual', id, uuid: 'u', seconds: 30, fix: null, contacts: [] }, true);
  applyRetention(now);
  expect(db.listTrips().map((t) => t.id).sort()).toEqual([sos, recent].sort());
  expect(db.clips().map((c) => [c.incidentId, c.state])).toEqual([['held', 'downloaded']]);
  expect(deleteTrip(sos)).toBe(false);
  expect(deleteAllTrips()).toEqual({ kept: 1 });
  expect(db.listTrips().map((t) => t.id)).toEqual([sos]);
  clearSos();
  expect(deleteTrip(sos)).toBe(true);
});

test('export holds trips and settings, without clips, heart rate, places or credentials', () => {
  useSettings.getState().set({ relayKey: 'secret-key', bleDeviceId: 'AA:BB' });
  const id = trip(1);
  db.addHr(id, now, 123);
  db.addEvent(id, now, 'alert', 'repeated', 'face drowsy');
  incident(id, 'c');
  clip('c', id, 1);
  expect(exportData()).toBe('file:///export.json');
  const text = (writeExport as jest.Mock).mock.calls[0]![0] as string;
  const data = JSON.parse(text);
  expect(data.trips).toHaveLength(1);
  expect(data.trips[0].events).toHaveLength(1);
  expect(data.settings.emergencyNumber).toBe('123');
  expect(text).not.toMatch(/secret-key|AA:BB|bpm|"lat"|file:\/\/\/c/);
});
