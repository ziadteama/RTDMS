import { parseAlert } from '@/pi/parse';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import type { SosSnapshot } from '@modules/sahi-native';
import { snapshots } from './sos-controller';

import { triggerSos } from './emergency';
import { startUnresponsiveMonitor } from './unresponsive';

jest.mock('./emergency', () => ({ triggerSos: jest.fn(() => 42) }));
jest.mock('./sos-controller', () => ({
  snapshots: jest.fn(() => []),
  active: (row: SosSnapshot) => row.stage === 'COUNTDOWN',
}));
const alert = (emergency?: 'unresponsive' | 'crash') => parseAlert({ pattern: 'max', reasons: [], t: 1, emergency });
beforeEach(() => { jest.clearAllMocks(); useLive.setState(INITIAL_LIVE); });

test('fires once per episode, including after cancellation or an offline gap', () => {
  const stop = startUnresponsiveMonitor();
  setLive({ connection: 'online', alert: alert('unresponsive') });
  setLive({ alert: alert('unresponsive') });
  setLive({ connection: 'offline', alert: null });
  setLive({ connection: 'online', alert: alert('unresponsive') });
  expect(triggerSos).toHaveBeenCalledTimes(1);
  expect(triggerSos).toHaveBeenCalledWith('unresponsive');
  setLive({ alert: alert() });
  setLive({ alert: alert('unresponsive') });
  expect(triggerSos).toHaveBeenCalledTimes(2);
  stop();
});

test('a vehicle crash from the Pi starts the crash SOS', () => {
  const stop = startUnresponsiveMonitor();
  setLive({ connection: 'online', alert: alert('crash') });
  expect(triggerSos).toHaveBeenCalledTimes(1);
  expect(triggerSos).toHaveBeenCalledWith('crash');
  stop();
});

test('does not start another unresponsive SOS while one is pending', () => {
  jest.mocked(snapshots).mockReturnValueOnce([{ kind: 'unresponsive', stage: 'COUNTDOWN' } as SosSnapshot]);
  setLive({ connection: 'online', alert: alert('unresponsive') });
  const stop = startUnresponsiveMonitor();
  expect(triggerSos).not.toHaveBeenCalled();
  stop();
});

test('does not start an unresponsive SOS while a crash or manual SOS is counting down', () => {
  for (const kind of ['crash', 'manual'] as const) {
    jest.clearAllMocks();
    jest.mocked(snapshots).mockReturnValueOnce([{ kind, stage: 'COUNTDOWN' } as SosSnapshot]);
    useLive.setState(INITIAL_LIVE);
    setLive({ connection: 'online', alert: alert('unresponsive') });
    const stop = startUnresponsiveMonitor();
    expect(triggerSos).not.toHaveBeenCalled();
    stop();
  }
});

test('retries a Pi emergency after a failed trigger and latches only after native acceptance', () => {
  const now = jest.spyOn(Date, 'now').mockReturnValue(100_000);
  jest.mocked(triggerSos).mockReturnValueOnce(-1);
  const stop = startUnresponsiveMonitor();
  try {
    setLive({ connection: 'online', alert: alert('crash') });
    setLive({ alert: alert('crash') });
    expect(triggerSos).toHaveBeenCalledTimes(1);
    now.mockReturnValue(105_000);
    setLive({ alert: alert('crash') });
    expect(triggerSos).toHaveBeenCalledTimes(2);
    now.mockReturnValue(120_000);
    setLive({ alert: alert('crash') });
    expect(triggerSos).toHaveBeenCalledTimes(2);
  } finally { stop(); now.mockRestore(); }
});
