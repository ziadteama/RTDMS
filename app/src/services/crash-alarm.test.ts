import { startCrashAlarm } from './crash-alarm';

type Fake = {
  startCrashAlarm: jest.Mock;
  setSiren: jest.Mock;
  stopCrashAlarm: jest.Mock;
  sayAlarm: jest.Mock;
  listenForOk: jest.Mock;
};

function fakeNative(heard: string[][]): Fake {
  return {
    startCrashAlarm: jest.fn(),
    setSiren: jest.fn(),
    stopCrashAlarm: jest.fn(),
    sayAlarm: jest.fn(() => Promise.resolve()),
    listenForOk: jest.fn(() => Promise.resolve(heard.shift() ?? [])),
  };
}

const flush = () => new Promise<void>((r) => setImmediate(r));
const instant = () => Promise.resolve();

describe('startCrashAlarm', () => {
  it('does nothing without the native module', () => {
    const stop = startCrashAlarm({ voiceCheck: true, secondsLeft: () => 30, onOk: jest.fn(), native: null });
    expect(() => stop()).not.toThrow();
  });

  it('siren only when the voice check is off', async () => {
    const n = fakeNative([]);
    const stop = startCrashAlarm({ voiceCheck: false, secondsLeft: () => 30, onOk: jest.fn(), native: n as never, sleep: instant });
    await flush();
    expect(n.startCrashAlarm).toHaveBeenCalledTimes(1);
    expect(n.sayAlarm).not.toHaveBeenCalled();
    stop();
    stop();
    expect(n.stopCrashAlarm).toHaveBeenCalledTimes(1);
  });

  it('asks, hears nothing, sirens again, then a spoken OK cancels', async () => {
    const n = fakeNative([[], ['help'], ["I'm OK"]]);
    const onOk = jest.fn();
    let left = 30;
    startCrashAlarm({ voiceCheck: true, secondsLeft: () => left--, onOk, native: n as never, sleep: instant });
    for (let i = 0; i < 20; i++) await flush();
    expect(n.listenForOk).toHaveBeenCalledTimes(3);
    expect(onOk).toHaveBeenCalledTimes(1);
    // quiet to ask, siren back after each miss
    expect(n.setSiren.mock.calls.map((c) => c[0])).toEqual([false, true, false, true, false]);
    expect(n.sayAlarm.mock.calls[0][0]).toContain('30 seconds');
  });

  it('stopping ends the loop without cancelling', async () => {
    const n = fakeNative([]);
    const onOk = jest.fn();
    // a sleep that yields, like the real 8 s one: stop() gets its turn
    const stop = startCrashAlarm({ voiceCheck: true, secondsLeft: () => 30, onOk, native: n as never, sleep: flush });
    await flush();
    stop();
    for (let i = 0; i < 10; i++) await flush();
    expect(n.listenForOk.mock.calls.length).toBeLessThanOrEqual(1);
    expect(onOk).not.toHaveBeenCalled();
  });
});
