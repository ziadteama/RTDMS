type Player = { play: jest.Mock; pause: jest.Mock; seekTo: jest.Mock; playing: boolean; currentTime: number };
const mockPlayers: Player[] = [];
const mockCreate = jest.fn(() => {
  const p: Player = { play: jest.fn(() => { p.playing = true; }), pause: jest.fn(() => { p.playing = false; }), seekTo: jest.fn().mockResolvedValue(undefined), playing: false, currentTime: 0 };
  mockPlayers.push(p);
  return p;
});
const mockMode = jest.fn().mockResolvedValue(undefined);
jest.mock('expo-audio', () => ({ createAudioPlayer: mockCreate, setAudioModeAsync: mockMode }));

const flush = async () => { await Promise.resolve(); await Promise.resolve(); };
const load = () => require('./voice-clips') as typeof import('./voice-clips');

beforeEach(() => {
  jest.resetModules();
  jest.clearAllMocks();
  mockPlayers.length = 0;
  jest.useFakeTimers();
});
afterEach(() => jest.useRealTimers());

test('every alert line has a recording; calibration keeps the phone voice', () => {
  const { clipFor } = load();
  const keys = ['voice.phone', 'voice.drowsy', 'voice.distracted', 'voice.drinking', 'voice.generic', 'voice.max'] as const;
  expect(new Set(keys.map((k) => clipFor(k))).size).toBe(keys.length);
  expect(keys.every((k) => clipFor(k))).toBe(true);
  expect(clipFor('cal.done')).toBeNull();
});

test.each([[30, 'sos30'], [28, 'sos30'], [27, 'sosSoon'], [20, 'sosSoon'], [10, 'sos10'], [9, 'sos10'], [8, 'sosSoon'], [3, 'sosSoon']])(
  'the SOS line never says a wrong number: %s s left -> %s', (s, clip) => {
    expect(load().clipFor('voice.sos', { s })).toBe(clip);
  });

test('plays from the start, over quieter music and with the screen off', async () => {
  const { loadClips, playClip } = load();
  loadClips();
  loadClips();
  expect(mockCreate).toHaveBeenCalledTimes(9);
  expect(mockMode).toHaveBeenCalledWith(expect.objectContaining({ shouldPlayInBackground: true, interruptionMode: 'duckOthers' }));
  const fallback = jest.fn();
  playClip('phone', fallback);
  await flush();
  expect(mockPlayers[0]!.seekTo).toHaveBeenCalledWith(0);
  expect(mockPlayers[0]!.play).toHaveBeenCalledTimes(1);
  jest.advanceTimersByTime(1000);
  expect(fallback).not.toHaveBeenCalled();
});

test('a clip held back (phone call) is dropped and falls back once', async () => {
  const { playClip, START_LIMIT_MS } = load();
  const fallback = jest.fn();
  mockCreate.mockImplementationOnce(() => {
    const p: Player = { play: jest.fn(), pause: jest.fn(), seekTo: jest.fn().mockResolvedValue(undefined), playing: false, currentTime: 0 };
    mockPlayers.push(p);
    return p;
  });
  playClip('phone', fallback);
  await flush();
  jest.advanceTimersByTime(START_LIMIT_MS);
  expect(fallback).toHaveBeenCalledTimes(1);
  expect(mockPlayers[0]!.pause).toHaveBeenCalled(); // never plays a stale alert later
});

test('a newer clip replaces the old one, which neither plays nor falls back', async () => {
  const { playClip } = load();
  const first = jest.fn();
  playClip('phone', first);
  playClip('danger', jest.fn());
  await flush();
  jest.advanceTimersByTime(1000);
  expect(mockPlayers[0]!.play).not.toHaveBeenCalled();
  expect(first).not.toHaveBeenCalled();
  expect(mockPlayers[5]!.play).toHaveBeenCalledTimes(1);
});

test('stopping before the start stays silent', async () => {
  const { playClip, stopClip } = load();
  const fallback = jest.fn();
  playClip('phone', fallback);
  stopClip();
  await flush();
  jest.advanceTimersByTime(1000);
  expect(mockPlayers[0]!.play).not.toHaveBeenCalled();
  expect(fallback).not.toHaveBeenCalled();
});

test('a player that throws, or a build without the audio module, falls back', async () => {
  const { playClip } = load();
  mockCreate.mockImplementationOnce(() => { throw new Error('no native module'); });
  const missing = jest.fn();
  playClip('phone', missing);
  expect(missing).toHaveBeenCalledTimes(1);
  const broken = jest.fn();
  playClip('drowsy', jest.fn());
  mockPlayers[0]!.seekTo.mockRejectedValueOnce(new Error('released'));
  playClip('phone', broken);
  await flush();
  expect(broken).toHaveBeenCalledTimes(1);
});
