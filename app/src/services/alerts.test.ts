import * as Speech from 'expo-speech';
import { AppState, Vibration } from 'react-native';
import SahiNative from '@modules/sahi-native';
import { parseAlert } from '@/pi/parse';
import type { AlertPattern } from '@/pi/types';
import { INITIAL_LIVE, setLive, useLive } from '@/state/live';
import { speak, startAlertEngine } from './alerts';
import { clipFor, playClip, stopClip } from './voice-clips';

jest.mock('expo-speech', () => ({ stop: jest.fn().mockResolvedValue(undefined), speak: jest.fn() }));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { notify: jest.fn(), cancel: jest.fn() } }));
// No recording by default: these tests follow the phone's own voice. Clip tests are at the end.
jest.mock('./voice-clips', () => ({ clipFor: jest.fn(() => null), loadClips: jest.fn(), playClip: jest.fn(), stopClip: jest.fn() }));
// present() cancels before notify so the Android channel re-alerts on the same id.
const mockOn = { enabled: true, sensitivity: 'normal', sound: true, vibration: true };
const mockSettings = {
  sound: true, volume: 1, gentleStart: false, gentleStartedAt: null as number | null,
  alerts: { drowsiness: mockOn, distraction: mockOn, phone: mockOn, drinking: mockOn },
};
jest.mock('@/state/settings', () => ({ useSettings: { getState: () => mockSettings } }));
const vibrate = jest.spyOn(Vibration, 'vibrate').mockImplementation(() => {});
jest.spyOn(Vibration, 'cancel').mockImplementation(() => {});
const notify = () => jest.mocked(SahiNative!.notify);
const send = (pattern: AlertPattern, episode: number | null = 1) =>
  setLive({ connection: 'online', alert: parseAlert({ pattern, episode, reasons: [], t: Date.now() }) });
const flush = async () => { await Promise.resolve(); };
let stop: () => void;
beforeEach(() => {
  jest.useFakeTimers();
  jest.clearAllMocks();
  mockSettings.alerts = { drowsiness: mockOn, distraction: mockOn, phone: mockOn, drinking: mockOn };
  AppState.currentState = 'background';
  useLive.setState(INITIAL_LIVE);
  stop = startAlertEngine();
});
afterEach(() => { stop(); jest.useRealTimers(); });

test('many notifies and keep-alives present once, escalation and new episodes present again', async () => {
  send('short_beep');
  for (let i = 0; i < 20; i++) { send('short_beep'); setLive({ lastOkAt: i }); }
  await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  expect(vibrate).toHaveBeenCalledTimes(1);
  expect(SahiNative?.notify).toHaveBeenCalledTimes(1);
  send('continuous'); await flush();
  send('continuous'); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(2);
  send('continuous', 2); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(3);
  send('none', 2);
  // present() cancels before each notify; stop() cancels once more on clear.
  expect(SahiNative?.cancel).toHaveBeenCalledTimes(4);
  expect(Speech.stop).toHaveBeenCalledTimes(4);
  // FR-ALT-5: the same mild alert is not repeated within a minute.
  send('short_beep', 3); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(3);
  send('none', 3);
  jest.advanceTimersByTime(61_000);
  send('short_beep', 4); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(4);
});

test.each(['repeated', 'continuous', 'max'] as const)('%s retains haptic cadence with voice no faster than 8 seconds', async (pattern) => {
  send(pattern); await flush();
  const cadence = { repeated: 8000, continuous: 5000, max: 4000 }[pattern];
  let voices = 1;
  let lastVoice = 0;
  for (let elapsed = cadence; elapsed <= 40000; elapsed += cadence) {
    jest.advanceTimersByTime(cadence); await flush();
    const calls = jest.mocked(Speech.speak).mock.calls.length;
    if (calls > voices) { expect(elapsed - lastVoice).toBeGreaterThanOrEqual(8000); lastVoice = elapsed; voices = calls; }
  }
  expect(voices).toBeGreaterThan(1);
  expect(vibrate).toHaveBeenCalledTimes(1 + Math.floor(40000 / cadence));
  expect(SahiNative?.notify).toHaveBeenCalledTimes(1);
});

test('awaits stop before speaking and discards superseded or ended requests', async () => {
  let resolve!: () => void;
  jest.mocked(Speech.stop).mockImplementationOnce(() => new Promise<void>((done) => { resolve = done; }));
  speak('voice.generic');
  expect(Speech.speak).not.toHaveBeenCalled();
  speak('voice.max'); await flush();
  resolve(); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  const speechOrder = jest.mocked(Speech.speak).mock.invocationCallOrder[0]!;
  expect(jest.mocked(Speech.stop).mock.invocationCallOrder[1]).toBeLessThan(speechOrder);
  send('max'); send('none'); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
});

test('calibration immediately stops output and silences all alert updates and repeats', async () => {
  send('max'); await flush();
  setLive({ calibrating: true });
  // one cancel from present(max), one from stop() on calibrating
  expect(SahiNative?.cancel).toHaveBeenCalledTimes(2);
  jest.clearAllMocks();
  send('max', 2); send('continuous', 3);
  jest.advanceTimersByTime(30000); await flush();
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(vibrate).not.toHaveBeenCalled();
  expect(SahiNative?.notify).not.toHaveBeenCalled();
  setLive({ calibrating: false }); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
});

test('null episodes use escalation only', async () => {
  send('continuous', null); await flush();
  send('continuous', null); send('repeated', null); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  send('continuous', null); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(2);
  send('none', null); send('short_beep', null); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(3);
});

const sendReason = (pattern: AlertPattern, reason: string, episode = 1) =>
  setLive({ connection: 'online', alert: parseAlert({ pattern, episode, reasons: [reason], t: Date.now() }) });

test('a category switched off is silent, and the strongest alarm ignores the switch', async () => {
  const off = { ...mockOn, enabled: false };
  mockSettings.alerts = { drowsiness: off, distraction: off, phone: off, drinking: off };
  sendReason('repeated', 'face drowsy'); await flush();
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(vibrate).not.toHaveBeenCalled();
  expect(notify()).not.toHaveBeenCalled();
  sendReason('max', 'face drowsy'); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  expect(vibrate).toHaveBeenCalledTimes(1);
  expect(notify().mock.calls[0]?.slice(1, 4)).toEqual(['alerts_max', 'Pull over and rest', 'Strongest alarm']);
});

test('sound and vibration follow the category and pick the matching channel', async () => {
  mockSettings.alerts.phone = { ...mockOn, sound: false };
  sendReason('continuous', 'phone call'); await flush();
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(vibrate).toHaveBeenCalledTimes(1);
  expect(notify().mock.calls[0]?.slice(1, 4)).toEqual(['alerts_vib', 'Put the phone down', 'Phone in use']);
});

test('drinking is a mild reminder with its own words', async () => {
  sendReason('short_beep', 'drinking'); await flush();
  expect(Speech.speak).toHaveBeenCalledWith('Both hands on the wheel.', expect.anything());
  expect(notify().mock.calls[0]?.[2]).toBe('Both hands on the wheel');
});

test('a recorded line plays instead of the English voice, and ending the alert stops it', async () => {
  jest.mocked(clipFor).mockReturnValueOnce('phone');
  sendReason('continuous', 'phone call'); await flush();
  expect(clipFor).toHaveBeenCalledWith('voice.phone', undefined);
  expect(playClip).toHaveBeenCalledWith('phone', expect.any(Function));
  expect(Speech.speak).not.toHaveBeenCalled();
  expect(vibrate).toHaveBeenCalledTimes(1);
  expect(SahiNative?.notify).toHaveBeenCalledTimes(1);
  jest.mocked(stopClip).mockClear();
  send('none');
  expect(stopClip).toHaveBeenCalled();
});

test('a clip that fails is said in English, unless a newer line replaced it', async () => {
  jest.mocked(clipFor).mockReturnValueOnce('danger').mockReturnValueOnce('sos30');
  speak('voice.max');
  const late = jest.mocked(playClip).mock.calls[0]![1];
  speak('voice.sos', { s: 30 });
  late(); await flush();
  expect(Speech.speak).not.toHaveBeenCalled();
  jest.mocked(playClip).mock.calls[1]![1](); await flush();
  expect(Speech.speak).toHaveBeenCalledTimes(1);
  expect(Speech.speak).toHaveBeenCalledWith(expect.stringContaining('30 seconds'), expect.anything());
});
