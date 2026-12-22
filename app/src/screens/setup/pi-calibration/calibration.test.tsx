import { act, fireEvent, render, renderHook } from '@testing-library/react-native';
import { router } from 'expo-router';

import Onboarding from '@/app/(onboarding)/eye-calibration';
import { parseStatus } from '@/pi/parse';
import { speak } from '@/services/alerts';
import { pi } from '@/services/pi';
import { INITIAL_LIVE, useLive } from '@/state/live';

import { PiCalibrationScreen } from './index';
import { usePiCalibration } from './use-pi-calibration';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), canGoBack: () => true },
  Stack: { Screen: () => null },
  useIsFocused: () => true,
}));
jest.mock('@/services/poller', () => ({ startPoller: jest.fn(() => () => {}) }));
jest.mock('@/services/alerts', () => ({ speak: jest.fn() }));
jest.mock('@/services/pi', () => ({ pi: () => ({ send: mockSend, streamUrl: () => null }) }));
jest.mock('@/screens/drive/use-driving-lock', () => ({ useDrivingLock: () => false }));
jest.mock('@/components/live-view', () => ({ LiveView: () => null }));
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn() } }));
const mockSend = jest.fn().mockResolvedValue(undefined);

async function status(calibration: unknown, message = '', calibration_step?: string, calibration_left_s?: number) {
  await act(async () => useLive.setState({ status: parseStatus({ fps: 1, face: true, drowsiness: { calibration, message, calibration_step, calibration_left_s } }) }));
}
/** Intro, then the framing check with the face in view, then the run. */
async function startRun(view: Awaited<ReturnType<typeof render>>) {
  await fireEvent.press(view.getByText('Start'));
  await fireEvent.press(view.getByText('Continue'));
}
async function advance(ms: number) {
  await act(async () => jest.advanceTimersByTime(ms));
}
beforeEach(() => {
  jest.useFakeTimers();
  jest.clearAllMocks();
  mockSend.mockResolvedValue(undefined);
  useLive.setState({ ...INITIAL_LIVE, connection: 'online' });
});
afterEach(() => jest.useRealTimers());

test('ignores cached ok, observes calibrating after Start, latches ok and speaks once', async () => {
  await status('ok');
  const { result } = await renderHook(usePiCalibration);
  await act(async () => result.current.start());
  expect(pi().send).toHaveBeenCalledWith('POST', '/calibrate');
  await status('ok');
  expect(result.current.phase).toBe('starting');
  await status('calibrating');
  await status('ok');
  expect(result.current.phase).toBe('done');
  await status('lost');
  await advance(40_000);
  expect(result.current.phase).toBe('done');
  expect((speak as jest.Mock).mock.calls.filter(([key]) => key === 'cal.done')).toHaveLength(1);
});

test.each([['failed', ''], [null, 'calibration failed: no face'], [null, 'calibrated']])(
  'ignores a leftover %s / %s until the unit reports calibrating', async (calibration, message) => {
    const { result } = await renderHook(usePiCalibration);
    await act(async () => result.current.start());
    await status(calibration, message); // left over from the previous run
    expect(result.current.phase).toBe('starting');
    await status(message ? null : 'calibrating', message ? 'calibrating' : ''); // HTTP: message path
    await status(calibration, message);
    expect(result.current.phase).toBe(message === 'calibrated' ? 'done' : 'failed');
  },
);

test('no response fails at 15 seconds and retry ignores previous results', async () => {
  const { result } = await renderHook(usePiCalibration);
  await act(async () => result.current.start());
  await status('ok');
  await advance(14_999);
  expect(result.current.phase).toBe('starting');
  await advance(1);
  expect(result.current.phase).toBe('failed');
  expect(speak).toHaveBeenCalledWith('cal.failed');
  await act(async () => result.current.start());
  await status('ok');
  expect(result.current.phase).toBe('starting');
});

test('cap is 120 seconds from Start, regardless of step changes', async () => {
  const { result } = await renderHook(usePiCalibration);
  await act(async () => result.current.start());
  await advance(10_000);
  await status('calibrating', '', 'waiting_face');
  await advance(60_000);
  await status('calibrating', '', 'countdown_open', 3);
  await advance(49_999);
  expect(result.current.phase).toBe('following');
  await advance(1);
  expect(result.current.phase).toBe('failed');
  await status('ok');
  expect(result.current.phase).toBe('failed');
});

test('a step acknowledges Start but does not unlock leftover results', async () => {
  const { result } = await renderHook(usePiCalibration);
  await act(async () => result.current.start());
  await status(null, '', 'waiting_face');
  await advance(15_000);
  await status('ok');
  expect(result.current.phase).toBe('following');
  await status('calibrating');
  await status('ok');
  expect(result.current.phase).toBe('done');
});

test('unit steps drive text and speech once per entry, with no local countdown', async () => {
  await status(null);
  const view = await render(<PiCalibrationScreen />);
  await startRun(view);
  expect(view.getByText('Waiting for your Sahi unit…')).toBeTruthy();
  const steps = [
    ['waiting_face', 'We can’t see your face. Look toward the camera.', 'cal.waitingFace'],
    ['countdown_open', 'Keep your eyes open', 'cal.step1'],
    ['open', 'Keep your eyes open', null], // already spoken at the countdown
    ['countdown_closed', 'Close your eyes', 'cal.step2'],
    ['closed', 'Close your eyes', null],
  ] as const;
  for (const [step, text, speech] of steps) {
    jest.mocked(speak).mockClear();
    await status('calibrating', '', step, 2.2);
    expect(view.getByText(text)).toBeTruthy();
    expect(view.getByText('3 s')).toBeTruthy();
    await advance(5_000);
    expect(view.getByText('3 s')).toBeTruthy();
    await status('calibrating', '', step, 1);
    expect(view.getByText('1 s')).toBeTruthy();
    expect(speak).toHaveBeenCalledTimes(speech ? 1 : 0);
    if (speech) expect(speak).toHaveBeenCalledWith(speech);
  }
  await status('ok');
  expect(view.getByText('Calibration complete')).toBeTruthy();
  expect(view.queryByText('1 s')).toBeNull();
});

test('a late send rejection from an expired attempt cannot fail a retry', async () => {
  let reject!: (reason: Error) => void;
  mockSend.mockImplementationOnce(() => new Promise((_, fail) => { reject = fail; }));
  const { result } = await renderHook(usePiCalibration);
  await act(async () => { void result.current.start(); });
  await advance(15_000);
  await act(async () => result.current.start());
  await act(async () => reject(new Error('late failure')));
  expect(result.current.phase).toBe('starting');
  await status('calibrating');
  await status('ok');
  expect(result.current.phase).toBe('done');
});

test('send failure is retryable and duplicate taps only send once', async () => {
  mockSend.mockRejectedValueOnce(new Error('disconnected'));
  const { result } = await renderHook(usePiCalibration);
  await act(async () => { void result.current.start(); void result.current.start(); });
  expect(mockSend).toHaveBeenCalledTimes(1);
  expect(result.current.phase).toBe('failed');
});

test('onboarding uses the unit screen and Done continues to emergency contacts', async () => {
  await status(null);
  const view = await render(<Onboarding />);
  await startRun(view);
  await status('calibrating');
  await status('ok');
  await fireEvent.press(view.getByText('Continue'));
  expect(router.push).toHaveBeenCalledWith('/emergency-contacts');
});

test('onboarding can always skip until done; default Done goes back', async () => {
  useLive.setState({ connection: 'offline' });
  const view = await render(<Onboarding />);
  await fireEvent.press(view.getByText('Skip for now'));
  expect(router.push).toHaveBeenCalledWith('/emergency-contacts');
  await act(async () => useLive.setState({ connection: 'online' }));
  await status(null);
  expect(view.getByText('Skip for now')).toBeTruthy(); // online too: calibration is optional
  await startRun(view);
  await status('calibrating');
  await status('failed');
  expect(view.getByText('Skip for now')).toBeTruthy();
  await view.unmount();
  const regular = await render(<PiCalibrationScreen />);
  await startRun(regular);
  await status(null, 'calibrating');
  await status(null, 'calibrated');
  await fireEvent.press(regular.getByText('Continue'));
  expect(router.back).toHaveBeenCalled();
});

test('a refused reading and a run that never happened say different things', async () => {
  await status(null);
  const view = await render(<PiCalibrationScreen />);
  await startRun(view);
  await status('calibrating');
  await status('failed');
  expect(view.getByText('Let’s try that again')).toBeTruthy();
  await fireEvent.press(view.getByText('Try again'));
  await advance(15_000);
  expect(view.getByText('Couldn’t calibrate')).toBeTruthy();
});

test('the unit cannot be asked to measure before it sees a face', async () => {
  const view = await render(<PiCalibrationScreen />);
  await fireEvent.press(view.getByText('Start'));
  await fireEvent.press(view.getByText('Continue'));
  expect(mockSend).not.toHaveBeenCalled();
});

jest.mock('react-native-reanimated', () => ({
  __esModule: true,
  default: { View: jest.requireActual('react-native').View },
  useReducedMotion: () => true,
  cubicBezier: () => () => 0,
}));

test('alert mute follows starting/following and clears on done, failed and unmount', async () => {
  const { result, unmount } = await renderHook(usePiCalibration);
  await act(async () => result.current.start());
  expect(useLive.getState().calibrating).toBe(true);
  await status('calibrating');
  expect(useLive.getState().calibrating).toBe(true);
  await status('ok');
  expect(useLive.getState().calibrating).toBe(false);
  await act(async () => result.current.start());
  await advance(15000);
  expect(useLive.getState().calibrating).toBe(false);
  await act(async () => result.current.start());
  expect(useLive.getState().calibrating).toBe(true);
  await unmount();
  expect(useLive.getState().calibrating).toBe(false);
});
