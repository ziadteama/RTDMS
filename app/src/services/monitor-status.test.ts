import SahiNative from '@modules/sahi-native';
import { parseAlert, parseStatus } from '@/pi/parse';
import { statusAt } from '@/demo/scenario';
import { db } from '@/state/db';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { BEAT_MS, GAP_MS, lastDriveHasGap, monitoringText, startMonitorStatus } from './monitor-status';

let mockTrip: number | null = null;
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: {
  keepAlive: jest.fn(), updateMonitoring: jest.fn(() => true), armStopNotice: jest.fn(), cancelStopNotice: jest.fn(),
} }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('./monitor', () => ({ LOCATION_TASK: 'sahi-location' }));
jest.mock('./trips', () => ({ currentTripId: () => mockTrip }));
jest.mock('./sos-controller', () => ({ active: () => false, snapshots: () => [], watchSos: () => () => {} }));

const native = jest.mocked(SahiNative!);
const T0 = 1_800_000_000_000;
const online = () => setLive({ connection: 'online', gpsAt: Date.now(), status: parseStatus(statusAt(5)) });

beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(T0);
  jest.clearAllMocks();
  native.updateMonitoring.mockReturnValue(true);
  db.wipe();
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
  mockTrip = null;
});
afterEach(() => jest.useRealTimers());

/** A process that dies: timers vanish and no cleanup runs. */
function dieDuringDrive(): number {
  online();
  mockTrip = db.startTrip(Date.now(), false);
  startMonitorStatus();
  jest.clearAllTimers();
  return mockTrip;
}

test('a process killed mid-drive leaves a gap on that trip, found on the next start', () => {
  const trip = dieDuringDrive();
  jest.setSystemTime(T0 + 10 * 60_000);
  mockTrip = null;
  const stop = startMonitorStatus();
  expect(db.monitoring(trip)).toEqual([{ at: T0, gapUntil: T0 + 10 * 60_000 }]);
  expect(lastDriveHasGap()).toBe(true);
  stop();
});

test('a silence while the app was frozen is a gap; steady beats are not', () => {
  online();
  mockTrip = db.startTrip(T0, false);
  const stop = startMonitorStatus();
  jest.advanceTimersByTime(10 * BEAT_MS);
  expect(db.monitoring(mockTrip)).toEqual([]);
  jest.setSystemTime(Date.now() + GAP_MS + 1);
  jest.advanceTimersByTime(BEAT_MS);
  expect(db.monitoring(mockTrip)).toHaveLength(1);
  stop();
});

test('a normal trip end and a pause are never gaps', () => {
  online();
  const ended = db.startTrip(T0, false);
  mockTrip = ended;
  startMonitorStatus();
  db.saveTrip(ended, { endedAt: T0 + 1000 });
  jest.clearAllTimers();
  jest.setSystemTime(T0 + 3_600_000);
  mockTrip = db.startTrip(Date.now(), false);
  const stop = startMonitorStatus();
  useSettings.getState().set({ paused: true });
  stop();
  expect(db.monitoring(ended)).toEqual([]);
  expect(db.monitoring(mockTrip).map((m) => m.gapUntil)).toEqual([null]);
  expect(lastDriveHasGap()).toBe(false);
  jest.setSystemTime(Date.now() + 3_600_000);
  startMonitorStatus()();
  expect(lastDriveHasGap()).toBe(false);
});

test('a drive whose unit was already gone is finished, not broken', () => {
  online();
  const trip = db.startTrip(T0, false);
  mockTrip = trip;
  const stop = startMonitorStatus();
  setLive({ connection: 'offline' });
  jest.advanceTimersByTime(BEAT_MS);
  jest.clearAllTimers();
  jest.setSystemTime(T0 + 3_600_000);
  mockTrip = null;
  startMonitorStatus()();
  expect(db.monitoring(trip)).toEqual([]);
  stop();
});

test('the notification says what is true: monitoring, unit lost, the alert, no GPS', () => {
  online();
  expect(monitoringText(false)).toEqual(['Monitoring this trip', 'Your unit is connected.']);
  setLive({ gpsAt: null });
  expect(monitoringText(false)).toEqual(['Monitoring this trip', 'Crash detection is off: no GPS.']);
  setLive({ alert: parseAlert({ pattern: 'repeated', episode: 1, reasons: ['face drowsy'], t: 1 }) });
  expect(monitoringText(false)).toEqual(['Take a break soon', 'You look drowsy']);
  expect(monitoringText(true)[0]).toBe('SOS in progress');
  setLive({ connection: 'offline' });
  expect(monitoringText(false)).toEqual(['Unit not connected', 'Sahi is not watching']);
});

test('it is updated at once, keeps JS alive, and cleans up on stop', () => {
  online();
  const stop = startMonitorStatus();
  expect(native.keepAlive).toHaveBeenLastCalledWith(true);
  setLive({ connection: 'offline' });
  expect(native.updateMonitoring).toHaveBeenLastCalledWith('sahi-location', 'Unit not connected', 'Sahi is not watching', '', expect.any(String));
  stop();
  expect(native.cancelStopNotice).toHaveBeenCalled();
  expect(native.keepAlive).toHaveBeenLastCalledWith(false);
});

test('a service Android refused is shown to the driver, and cleared when it runs', () => {
  native.updateMonitoring.mockReturnValue(false);
  const stop = startMonitorStatus();
  expect(useLive.getState().serviceRefused).toBe(false);
  expect(native.updateMonitoring.mock.calls.at(-1)?.[3]).toBe('');
  jest.advanceTimersByTime(BEAT_MS);
  expect(native.updateMonitoring.mock.calls.at(-1)?.[3]).toBe('Monitoring stopped');
  expect(useLive.getState().serviceRefused).toBe(true);
  native.updateMonitoring.mockReturnValue(true);
  jest.advanceTimersByTime(BEAT_MS);
  expect(useLive.getState().serviceRefused).toBe(false);
  stop();
});
