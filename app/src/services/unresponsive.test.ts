import { parseAlert } from '@/pi/parse';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { db } from '@/state/db';

import { triggerSos } from './emergency';
import { startUnresponsiveMonitor } from './unresponsive';

jest.mock('./emergency', () => ({ triggerSos: jest.fn() }));
jest.mock('@/state/db', () => ({ db: { incidents: jest.fn(() => []) } }));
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
  jest.mocked(db.incidents).mockReturnValueOnce([{ kind: 'unresponsive', outcome: 'pending', t: Date.now() }] as ReturnType<typeof db.incidents>);
  setLive({ connection: 'online', alert: alert('unresponsive') });
  const stop = startUnresponsiveMonitor();
  expect(triggerSos).not.toHaveBeenCalled();
  stop();
});

test('does not start an unresponsive SOS while a crash or manual SOS is counting down', () => {
  for (const kind of ['crash', 'manual'] as const) {
    jest.clearAllMocks();
    jest.mocked(db.incidents).mockReturnValueOnce([{ kind, outcome: 'pending', t: Date.now() }] as ReturnType<typeof db.incidents>);
    useLive.setState(INITIAL_LIVE);
    setLive({ connection: 'online', alert: alert('unresponsive') });
    const stop = startUnresponsiveMonitor();
    expect(triggerSos).not.toHaveBeenCalled();
    stop();
  }
});

test('an SOS left pending because the app was closed does not block the next one', () => {
  jest.mocked(db.incidents).mockReturnValueOnce([{ kind: 'crash', outcome: 'pending', t: Date.now() - 10 * 60_000 }] as ReturnType<typeof db.incidents>);
  setLive({ connection: 'online', alert: alert('unresponsive') });
  const stop = startUnresponsiveMonitor();
  expect(triggerSos).toHaveBeenCalledWith('unresponsive');
  stop();
});
