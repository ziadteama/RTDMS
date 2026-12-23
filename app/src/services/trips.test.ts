import { parseAlert, parsePhysio, parseStatus } from '@/pi/parse';
import { db } from '@/state/db';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { disputeAlert, setPassenger, startTripManager } from './trips';

jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: {
  getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn(),
} }));

let stop: () => void;
beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(1800000000000);
  db.wipe();
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
  stop = startTripManager();
});
afterEach(() => { stop(); jest.useRealTimers(); });

test.each(['phone', 'pi', undefined] as const)('records %s timestamps for HR, alerts and states', (t_src) => {
  const t = 1795189202.4567;
  setLive({ connection: 'online',
    status: parseStatus({ fps: 10, face: true, t, t_src, drowsiness: { state: 'drowsy' } }),
    alert: parseAlert({ pattern: 'max', reasons: [], t, t_src }),
    physio: parsePhysio({ watch_connected: true, hr_bpm: 70, t, t_src }),
  });
  const id = db.openTrip()!.id;
  const at = t_src === 'phone' ? Math.round(t * 1000) : Date.now();
  expect(db.hr(id)).toEqual([expect.objectContaining({ t: at, bpm: 70 })]);
  expect(db.events(id).map((e) => [e.kind, e.t])).toEqual([['state', at], ['alert', at]]);
});

test('HR consent defaults on and off prevents future storage, including timer ticks', () => {
  expect(useSettings.getState().saveTripHeartRate).toBe(true);
  useSettings.getState().set({ saveTripHeartRate: false });
  setLive({ connection: 'online', physio: parsePhysio({ watch_connected: true, hr_bpm: 70, t: 1 }) });
  const id = db.openTrip()!.id;
  jest.advanceTimersByTime(60000);
  expect(db.hr(id)).toEqual([]);
  useSettings.getState().set({ saveTripHeartRate: true });
  setLive({ physio: parsePhysio({ watch_connected: true, hr_bpm: 72, t: 2 }) });
  expect(db.hr(id)).toHaveLength(1);
});

const DRIVING = () => parseStatus({ fps: 10, face: true, drowsiness: { state: 'alert' } });
const QUIET = () => parseAlert({ pattern: 'none', reasons: [], t: 1 });
/** One status a second, as the unit sends them. */
function drive(seconds: number, status = DRIVING, alert = QUIET) {
  for (let i = 0; i < seconds; i++) {
    jest.advanceTimersByTime(1000);
    setLive({ connection: 'online', status: status(), alert: alert() });
  }
}
const drowsy = () => parseStatus({ fps: 10, face: true, drowsiness: { state: 'drowsy', closure_ms: 3000 } });
const beep = () => parseAlert({ pattern: 'repeated', reasons: ['face drowsy'], t: 1 });

test('scores a watched drive with each deduction, its time and what was measured', () => {
  drive(200);
  drive(4, drowsy, beep);
  drive(200);
  const id = db.openTrip()!.id;
  const trip = db.getTrip(id)!;
  const event = db.events(id).find((e) => e.kind === 'alert')!;
  expect(trip).toMatchObject({ scoreVersion: 2, score: 94 });
  expect(trip.deductions).toEqual([expect.objectContaining({
    eventId: event.id, t: event.t, points: 6, reason: 'drowsy', source: 'unit',
    evidence: [{ measure: 'eyeClosure', value: 3, unit: 's' }, { measure: 'duration', value: 4, unit: 's' }],
  })]);
});

test('a short drive, a drive with no face and a unit that reports no alerts get no score', () => {
  drive(60);
  expect(db.openTrip()!.score).toBeNull();
  stop();
  db.wipe();
  useLive.setState(INITIAL_LIVE);
  stop = startTripManager();
  drive(400, () => parseStatus({ fps: 10, face: false, drowsiness: { state: 'unavailable' } }));
  expect(db.openTrip()!.score).toBeNull();
  stop();
  expect(db.listTrips()[0]!.score).toBeNull();
  db.wipe();
  useLive.setState(INITIAL_LIVE);
  stop = startTripManager();
  drive(400, DRIVING, () => null as never);
  expect(db.openTrip()!.score).toBeNull();
});

test('records the stretches it was not watching as gaps, which take no points', () => {
  drive(320);
  drive(20, () => parseStatus({ fps: 10, face: false }));
  drive(5);
  const id = db.openTrip()!.id;
  expect(db.monitoring(id)).toEqual([expect.objectContaining({ gapUntil: expect.any(Number) })]);
  expect(db.getTrip(id)!.score).toBe(100);
});

test('dispute and passenger recompute, can be undone, and survive a failed save', () => {
  drive(200);
  drive(4, drowsy, beep);
  drive(200);
  stop();
  const trip = db.listTrips()[0]!;
  const event = db.events(trip.id).find((e) => e.kind === 'alert')!;
  disputeAlert(trip.id, event.id, true, 'sun in my eyes');
  expect(db.getTrip(trip.id)!.score).toBe(100);
  expect(db.events(trip.id).find((e) => e.id === event.id)).toMatchObject({ disputed: true, note: 'sun in my eyes' });
  disputeAlert(trip.id, event.id, false);
  expect(db.getTrip(trip.id)!.score).toBe(94);
  const save = jest.spyOn(db, 'saveTrip').mockImplementationOnce(() => { throw new Error('disk full'); });
  expect(() => disputeAlert(trip.id, event.id, true)).toThrow('disk full');
  expect(db.events(trip.id).find((e) => e.id === event.id)!.disputed).toBe(false);
  expect(db.getTrip(trip.id)!.score).toBe(94);
  save.mockRestore();
  setPassenger(trip.id, true);
  expect(db.getTrip(trip.id)).toMatchObject({ role: 'passenger', score: 94 });
  setPassenger(trip.id, false);
  expect(db.getTrip(trip.id)!.role).toBe('driver');
});

test('a trip left open is finished from what was saved; an old trip keeps its score', () => {
  stop();
  const old = db.startTrip(Date.now() - 100_000, false);
  db.saveTrip(old, { score: 73 });
  stop = startTripManager();
  expect(db.getTrip(old)).toMatchObject({ score: 73, scoreVersion: null, endedAt: expect.any(Number) });
});

test('opening the app briefly leaves no trip, unless something happened in it', () => {
  drive(30);
  stop();
  expect(db.listTrips()).toHaveLength(0);
  useLive.setState(INITIAL_LIVE);
  stop = startTripManager();
  drive(20);
  drive(4, drowsy, beep);
  stop();
  expect(db.listTrips()).toHaveLength(1);
});

test('keeps an unscored short drive with a recorded monitoring gap', () => {
  drive(40);
  const id = db.openTrip()!.id;
  const until = Date.now();
  db.addMonitoring(id, until - 15_000, until);
  stop();
  expect(db.getTrip(id)).toMatchObject({ score: null, endedAt: until });
  expect(db.monitoring(id)).toContainEqual({ at: until - 15_000, gapUntil: until });
});
