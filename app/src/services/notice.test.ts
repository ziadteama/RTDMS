import * as Speech from 'expo-speech';
import { AppState } from 'react-native';

import SahiNative from '@modules/sahi-native';
import { statusAt } from '@/demo/scenario';
import { t } from '@/i18n';
import { parseAlert, parseStatus } from '@/pi/parse';
import type { AlertPattern } from '@/pi/types';
import { db } from '@/state/db';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { NOTICE_NOTIFICATION_ID, startNotice } from './notice';

jest.mock('expo-haptics', () => ({}));
jest.mock('expo-speech', () => ({ stop: jest.fn().mockResolvedValue(undefined), speak: jest.fn() }));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { notify: jest.fn(), cancel: jest.fn() } }));
jest.mock('./emergency', () => ({ triggerSos: jest.fn() }));
jest.mock('@/state/db', () => ({ db: { incidents: jest.fn(() => []) } }));

const good = parseStatus(statusAt(5));
const covered = parseStatus({ ...statusAt(115), camera_covered: true });
const noFace = parseStatus(statusAt(115));
const alert = (pattern: AlertPattern) => parseAlert({ pattern, episode: 1, reasons: [], t: 1 });
const drive = (kmh = 50) => setLive({ speedKmh: kmh, gpsAt: Date.now() });
/** Advances the clock; `kmh` keeps the GPS fix fresh. */
const wait = async (ms: number, kmh?: number) => {
  for (let i = 0; i < ms; i += 1000) {
    if (kmh !== undefined) drive(kmh);
    await jest.advanceTimersByTimeAsync(1000);
  }
};
const spoken = () => jest.mocked(Speech.speak).mock.calls.map((c) => c[0]);
const shown = () => useLive.getState().notice;
let stop: () => void;

beforeEach(() => {
  jest.useFakeTimers();
  jest.clearAllMocks();
  AppState.currentState = 'active';
  useSettings.setState({ sound: true });
  jest.mocked(db.incidents).mockReturnValue([]);
  useLive.setState(INITIAL_LIVE);
  stop = startNotice();
  setLive({ connection: 'online', status: good, alert: alert('none') });
});
afterEach(() => { stop(); jest.useRealTimers(); });

test('moving: shows and says it once, without a notification while the app is on screen', async () => {
  setLive({ status: covered });
  await wait(7000, 50);
  expect(shown()).toBeNull();
  await wait(2000, 50);
  expect(shown()).toBe('covered');
  await wait(20_000, 50);
  expect(spoken()).toEqual([t('voice.notice.covered')]);
  expect(SahiNative?.notify).not.toHaveBeenCalled();
  setLive({ status: good });
  await wait(3000, 50);
  expect(shown()).toBeNull();
});

test('parked: silent until the car moves, and a stale GPS speed is not moving', async () => {
  setLive({ status: covered });
  await wait(30_000, 0);
  expect(shown()).toBe('covered');
  setLive({ speedKmh: 50, gpsAt: Date.now() - 60_000 });
  await wait(3000);
  expect(spoken()).toEqual([]);
  await wait(2000, 30);
  expect(spoken()).toEqual([t('voice.notice.covered')]);
});

test('an alarm hides the notice and keeps it silent', async () => {
  setLive({ status: covered, alert: alert('repeated') });
  await wait(20_000, 50);
  expect(shown()).toBeNull();
  expect(spoken()).toEqual([]);
  setLive({ alert: alert('none') });
  await wait(1000, 50);
  expect(shown()).toBe('covered');
  expect(spoken()).toHaveLength(1);
  setLive({ alert: alert('max') });
  expect(shown()).toBeNull();
});

test('silent while an SOS is running, then says it', async () => {
  jest.mocked(db.incidents).mockImplementation(() => [{ kind: 'crash', outcome: 'pending', t: Date.now() }] as ReturnType<typeof db.incidents>);
  setLive({ status: covered });
  await wait(20_000, 50);
  expect(spoken()).toEqual([]);
  jest.mocked(db.incidents).mockReturnValue([]);
  await wait(2000, 50);
  expect(spoken()).toHaveLength(1);
});

test('a lost unit is a notice only after it was online', async () => {
  setLive({ connection: 'offline', alert: null });
  await wait(10_000, 50);
  expect(shown()).toBe('unit');
  expect(spoken()).toEqual([t('voice.notice.unit')]);
  stop();
  expect(shown()).toBeNull();
  stop = startNotice();
  await wait(20_000, 50);
  expect(shown()).toBeNull();
});

test('a unit that went off with the parked car is not announced on a later ride, but stays on screen', async () => {
  setLive({ connection: 'offline', alert: null });
  await wait(10 * 60_000, 0);
  await wait(20_000, 50);
  expect(spoken()).toEqual([]);
  expect(shown()).toBe('unit');
  setLive({ connection: 'online', status: good, alert: alert('none') });
  await wait(3000, 50);
  setLive({ connection: 'offline', alert: null }); // a new loss, mid-drive
  await wait(10_000, 50);
  expect(spoken()).toEqual([t('voice.notice.unit')]);
});

test('off screen: posts under its own id, updates the reason, and cancels when it clears', async () => {
  AppState.currentState = 'background';
  setLive({ status: covered });
  await wait(9000, 50);
  setLive({ status: noFace });
  await wait(5000, 50);
  expect(jest.mocked(SahiNative!.notify).mock.calls.map((c) => [c[0], c[3]])).toEqual([
    [NOTICE_NOTIFICATION_ID, t('notice.covered')], [NOTICE_NOTIFICATION_ID, t('notice.face')]]);
  expect(spoken()).toHaveLength(1);
  setLive({ connection: 'offline', alert: null });
  await wait(90_000, 50);
  expect(SahiNative?.cancel).not.toHaveBeenCalled(); // a real loss must not look resolved
  setLive({ connection: 'online', status: good, alert: alert('none') });
  await wait(3000, 50);
  expect(SahiNative?.cancel).toHaveBeenCalledWith(NOTICE_NOTIFICATION_ID);
});

test('sound off: shown but not spoken; calibrating: no notice', async () => {
  useSettings.setState({ sound: false });
  setLive({ status: covered });
  await wait(10_000, 50);
  expect(shown()).toBe('covered');
  expect(spoken()).toEqual([]);
  setLive({ calibrating: true });
  await wait(3000, 50);
  expect(shown()).toBeNull();
});

test('no timer runs while monitoring works', () => {
  expect(jest.getTimerCount()).toBe(0);
});
