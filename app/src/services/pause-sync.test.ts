import { setBleLinkForTest } from '@/pi/ble';
import { FakeBleLink } from '@/pi/ble/fake-link';
import { INITIAL_LIVE, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { PAUSE_RETRY_MS, startPauseSync } from './pause-sync';
import { pi } from './pi';

jest.mock('./pi', () => ({ pi: jest.fn() }));

const get = jest.fn();
const send = jest.fn();
const flush = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };
let link: FakeBleLink;
let stop: () => void;

beforeEach(() => {
  jest.useFakeTimers();
  link = new FakeBleLink();
  setBleLinkForTest(link);
  jest.mocked(pi).mockReturnValue({ get, send } as never);
  get.mockReset().mockResolvedValue({ capabilities: ['paused'] });
  send.mockReset().mockImplementation(async (_m: string, _p: string, body: unknown) => body);
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
});
afterEach(() => { stop(); setBleLinkForTest(null); jest.useRealTimers(); });

const unitPause = () => useLive.getState().unitPause;

test('a pause made while the unit is away is sent on connect, again after a reconnect, then resumed', async () => {
  stop = startPauseSync();
  useSettings.getState().set({ paused: true });
  await flush();
  expect(send).not.toHaveBeenCalled();
  expect(unitPause()).toBe('waiting');
  link.setState('online');
  await flush();
  expect(send).toHaveBeenLastCalledWith('PUT', '/settings', { paused: true });
  expect(unitPause()).toBe('confirmed');
  link.setState('offline');
  expect(unitPause()).toBe('waiting');
  link.setState('online');
  await flush();
  expect(send).toHaveBeenCalledTimes(2);
  useSettings.getState().set({ paused: false });
  await flush();
  expect(send).toHaveBeenLastCalledWith('PUT', '/settings', { paused: false });
});

test('a pause the unit did not echo is not confirmed, and is retried', async () => {
  send.mockResolvedValueOnce({ paused: false });
  useSettings.getState().set({ paused: true });
  link.setState('online');
  stop = startPauseSync();
  await flush();
  expect(unitPause()).toBe('waiting');
  jest.advanceTimersByTime(PAUSE_RETRY_MS);
  await flush();
  expect(unitPause()).toBe('confirmed');
});

test('an older unit is never written to and never shown as paused', async () => {
  get.mockResolvedValue({ capabilities: ['category_sensitivity'] });
  useSettings.getState().set({ paused: true });
  link.setState('online');
  stop = startPauseSync();
  await flush();
  expect(unitPause()).toBe('unsupported');
  expect(send).not.toHaveBeenCalled();
});
