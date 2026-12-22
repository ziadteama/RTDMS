import { render, screen } from '@testing-library/react-native';

import { statusAt } from '@/demo/scenario';
import { parseAlert, parseStatus } from '@/pi/parse';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { Driving } from './driving';
import { Live } from './index';
import { resetDrivingLock } from './use-driving-lock';

jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('expo-router', () => ({ router: { push: jest.fn() }, useIsFocused: () => true }));
jest.mock('expo-keep-awake', () => ({ useKeepAwake: jest.fn() }));
jest.mock('@/components/app-tabs', () => ({ useTabBar: { setState: jest.fn() } }));
jest.mock('@/components/trip-card', () => ({ TripCard: () => null }));
jest.mock('@/services/emergency', () => ({ triggerSos: jest.fn() }));
jest.mock('@/services/monitor-status', () => ({ lastDriveHasGap: () => false }));
jest.mock('@/services/trips', () => ({ currentTripId: () => null }));

const online = (patch: Parameters<typeof setLive>[0] = {}) =>
  setLive({ connection: 'online', status: parseStatus(statusAt(5)), gpsAt: Date.now(), speedKmh: 0, armReason: 'too_slow', ...patch });
const alarm = (pattern: string, reason: string) => parseAlert({ pattern, episode: 1, reasons: [reason], t: 1 });

beforeEach(() => {
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
  resetDrivingLock();
});

test('parked and ready says crash detection is on only when it can arm', async () => {
  online();
  await render(<Live />);
  expect(screen.getByText('Ready when you are')).toBeTruthy();
  expect(screen.getByText('Crash detection is on')).toBeTruthy();
});

test('no GPS says crash detection is off', async () => {
  online({ gpsAt: null, speedKmh: null });
  await render(<Live />);
  expect(screen.getByText('Crash detection is off')).toBeTruthy();
  expect(screen.queryByText('Crash detection is on')).toBeNull();
});

test('a silent motion sensor also reads as off', async () => {
  online({ armReason: 'no_motion' });
  await render(<Live />);
  expect(screen.getByText('Crash detection is off')).toBeTruthy();
});

test('an alarm takes the screen even when parked', async () => {
  online({ alert: alarm('continuous', 'phone call') });
  await render(<Live />);
  expect(screen.getByText('Put the\nphone down')).toBeTruthy();
  expect(screen.queryByText('Ready when you are')).toBeNull();
});

test.each([
  ['short_beep', 'face distracted', 'Eyes on\nthe road'],
  ['short_beep', 'drinking', 'Both hands\non the wheel'],
  ['repeated', 'face drowsy', 'Take a\nbreak soon'],
  ['max', 'face drowsy', 'Pull over\nand rest'],
])('%s for %s shows its instruction', async (pattern, reason, words) => {
  online({ speedKmh: 62, alert: alarm(pattern, reason) });
  await render(<Driving />);
  expect(screen.getByText(words)).toBeTruthy();
  expect(screen.getByText('62 km/h')).toBeTruthy();
});

test('driving with the unit lost says Sahi is not watching, and unknown speed says so', async () => {
  setLive({ connection: 'offline' });
  await render(<Driving />);
  expect(screen.getByText('Unit not connected')).toBeTruthy();
  expect(screen.getByText('Sahi is not watching')).toBeTruthy();
  expect(screen.getByText('Speed unavailable')).toBeTruthy();
});
