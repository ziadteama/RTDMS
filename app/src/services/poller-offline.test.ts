import { statusAt } from '@/demo/scenario';
import { INITIAL_LIVE, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { pi } from './pi';
import { startPoller } from './poller';

jest.mock('@modules/sahi-native', () => null);
jest.mock('@/pi/ble', () => ({ getBleLink: () => ({ state: 'idle', onState: () => () => {} }) }));
jest.mock('./pi', () => ({ pi: jest.fn() }));

test('offline on the third failed poll, then back without a tap', async () => {
  jest.useFakeTimers();
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
  let up = true;
  const get = jest.fn(async (path: string) => {
    if (!up) throw new Error('down');
    return path === '/status' ? statusAt(1) : {};
  });
  jest.mocked(pi).mockReturnValue({ kind: 'http', get } as never);
  const stop = startPoller();
  await jest.advanceTimersByTimeAsync(100);
  expect(useLive.getState().connection).toBe('online');
  up = false;
  // Three polls at 200 ms: offline well inside a second.
  await jest.advanceTimersByTimeAsync(700);
  expect(useLive.getState().connection).toBe('offline');
  up = true;
  await jest.advanceTimersByTimeAsync(1100);
  expect(useLive.getState().connection).toBe('online');
  stop();
  jest.useRealTimers();
});
