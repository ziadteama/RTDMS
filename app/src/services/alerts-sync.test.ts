import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { RETRY_MS, startSensitivitySync } from './alerts-sync';
import { pi } from './pi';

jest.mock('./pi', () => ({ pi: jest.fn() }));

const get = jest.fn();
const send = jest.fn();
const echo = async (_m: string, _p: string, body: unknown) => body;
const flush = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };
let stop: () => void;

beforeEach(() => {
  jest.useFakeTimers();
  jest.mocked(pi).mockReturnValue({ get, send } as never);
  get.mockReset().mockResolvedValue({ capabilities: ['category_sensitivity'] });
  send.mockReset().mockImplementation(echo);
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
});
afterEach(() => { stop(); jest.useRealTimers(); });

const choosePhoneHigh = () => {
  const { alerts, set } = useSettings.getState();
  set({ alerts: { ...alerts, phone: { ...alerts.phone, sensitivity: 'high' } } });
};

test('a choice made while the unit is away is kept, sent on connect and saved only once echoed', async () => {
  stop = startSensitivitySync();
  choosePhoneHigh();
  await flush();
  expect(send).not.toHaveBeenCalled();
  expect(useLive.getState().sensitivitySync).toBe('waiting');
  setLive({ connection: 'online' });
  await flush();
  expect(send).toHaveBeenCalledWith('PUT', '/settings', {
    category_sensitivity: { drowsiness: 'normal', distraction: 'normal', phone: 'high', drinking: 'normal' },
  });
  expect(useLive.getState().sensitivitySync).toBe('saved');
});

test('an unconfirmed write is not shown as saved, and is retried', async () => {
  send.mockResolvedValueOnce({ sensitivity: 'normal' });
  setLive({ connection: 'online' });
  stop = startSensitivitySync();
  await flush();
  expect(useLive.getState().sensitivitySync).toBe('failed');
  jest.advanceTimersByTime(RETRY_MS);
  await flush();
  expect(useLive.getState().sensitivitySync).toBe('saved');
});

test('an older unit is told apart and never written to', async () => {
  get.mockResolvedValue({ contract: 1 });
  setLive({ connection: 'online' });
  stop = startSensitivitySync();
  await flush();
  expect(useLive.getState().sensitivitySync).toBe('unsupported');
  expect(send).not.toHaveBeenCalled();
});
