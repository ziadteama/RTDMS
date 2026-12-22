import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { router, useLocalSearchParams } from 'expo-router';
import * as Sharing from 'expo-sharing';

import { db } from '@/state/db';
import { INITIAL_LIVE, useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { EMPTY_SUMMARY } from '@/trips/model';
import { deductionFor, SCORE_VERSION } from '@/trips/score';

import Alert from './alert';
import Clips from './clips';
import Coaching from './coaching';
import { Trips } from './index';
import Player from './player';
import { TripDetail } from './recap';
import Replay from './replay';
import Score from './score';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), dismissTo: jest.fn(), replace: jest.fn(), canGoBack: () => true },
  useLocalSearchParams: jest.fn(() => ({})),
  useFocusEffect: (effect: () => void) => jest.requireActual('react').useEffect(effect, [effect]),
  useIsFocused: () => true,
  Stack: { Screen: () => null },
}));
jest.mock('expo', () => ({ ...jest.requireActual('expo'), useEvent: (_: unknown, __: string, initial: unknown) => initial }));
jest.mock('expo-video', () => ({ useVideoPlayer: () => ({ status: 'readyToPlay', playing: false, pause: jest.fn(), play: jest.fn() }), VideoView: () => null }));
jest.mock('expo-sharing', () => ({ shareAsync: jest.fn(() => Promise.resolve()) }));
jest.mock('react-native-gesture-handler', () => {
  const chain: object = new Proxy({}, { get: () => () => chain });
  return { GestureDetector: ({ children }: { children: React.ReactNode }) => children, Gesture: { Pan: () => chain, Tap: () => chain, Race: () => chain } };
});
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@/services/clips-files', () => ({
  clipFiles: { doneSize: () => 16_000_000, partSize: () => 0, remove: jest.fn(), etag: () => null, freeSpace: () => 1e12 },
  removeClipFiles: jest.fn(),
  writeExport: jest.fn(),
}));

const params = (p: Record<string, string>) => (useLocalSearchParams as jest.Mock).mockReturnValue(p);
const press = async (label: string | RegExp) => {
  await act(async () => fireEvent.press(screen.getAllByRole('button', { name: label })[0]!));
};
const T = new Date(2026, 11, 22, 17, 13).getTime();

function trip({ minutes = 46, alerts = true, score = 91 as number | null, gap = false } = {}) {
  const id = db.startTrip(T, false);
  if (alerts) {
    db.addEvent(id, T + 4 * 60_000, 'alert', 'short_beep', 'face distracted');
    db.addEvent(id, T + 21 * 60_000, 'alert', 'repeated', 'face drowsy');
  }
  if (gap) db.addMonitoring(id, T + 29 * 60_000, T + 30 * 60_000);
  db.saveTrip(id, {
    endedAt: T + minutes * 60_000, score, scoreVersion: SCORE_VERSION,
    deductions: db.events(id).map((e) => deductionFor(e)!),
    summary: { ...EMPTY_SUMMARY, onlineS: minutes * 60, watchedS: minutes * 60 },
  });
  return id;
}

beforeEach(() => {
  jest.clearAllMocks();
  db.wipe();
  useSettings.getState().reset();
  useSecure.setState({ piToken: null });
  useLive.setState(INITIAL_LIVE);
  params({});
  global.fetch = jest.fn().mockRejectedValue(new Error('offline')) as never;
});

test('D1 says it has no trips, then that three scored drives are needed, then shows the 14-day score', async () => {
  jest.useFakeTimers().setSystemTime(T + 86400_000);
  await render(<Trips />);
  expect(screen.getByText('No trips yet')).toBeTruthy();
  await act(async () => { trip(); trip(); });
  expect(screen.getByText('Still learning your usual')).toBeTruthy();
  await act(async () => { trip(); });
  expect(screen.getByText('Score over the last 14 days')).toBeTruthy();
  expect(screen.getByLabelText('91 out of 100')).toBeTruthy();
  jest.useRealTimers();
});

test('D2 scored: score, gap, alerts and a tip that is true for this drive', async () => {
  params({ id: String(trip({ gap: true })) });
  await render(<TripDetail />);
  expect(screen.getByText('Monitoring gap at 17:42')).toBeTruthy();
  expect(screen.getByText('2 alerts')).toBeTruthy();
  expect(screen.getByText('Take a break sooner')).toBeTruthy();
  expect(screen.getByText('Your eyes got heavy 21 minutes in.')).toBeTruthy();
  expect(screen.getByTestId('path-gap')).toBeTruthy();
});

test('D2 no alerts, too short, not watched, and a trip that could not finish', async () => {
  params({ id: String(trip({ alerts: false, score: 100 })) });
  const view = await render(<TripDetail />);
  expect(screen.getByText('No alerts recorded')).toBeTruthy();
  await act(async () => { params({ id: String(trip({ alerts: false, score: null, minutes: 0.7 })) }); });
  await view.rerender(<TripDetail key="short" />);
  expect(screen.getByText('This trip ended before there was enough driving to score it.')).toBeTruthy();
  expect(screen.getByText('Duration · 42 s')).toBeTruthy();
  await act(async () => { params({ id: String(trip({ score: null })) }); });
  await view.rerender(<TripDetail key="unwatched" />);
  expect(screen.getByText('Not enough to score')).toBeTruthy();
  let open = 0;
  await act(async () => { open = db.startTrip(T, false); });
  params({ id: String(open) });
  await view.rerender(<TripDetail key="open" />);
  expect(screen.getByText('Couldn’t finish this trip')).toBeTruthy();
  await press('Try again');
  expect(db.getTrip(open)!.endedAt).not.toBeNull();
});

test('D3 every alert and gap is reachable by a tap and by screen reader steps', async () => {
  params({ trip: String(trip({ gap: true })) });
  await render(<Replay />);
  expect(screen.getByText('Set off at 17:13')).toBeTruthy();
  await press(/^Heavy eyes/);
  expect(screen.getByText('Heavy eyes at 17:34')).toBeTruthy();
  await press(/^Monitoring gap/);
  expect(screen.getByText('Sahi was not watching here.')).toBeTruthy();
  expect(screen.getByText('Check your unit')).toBeTruthy();
  const marker = screen.getByLabelText('Move through the drive');
  await act(async () => fireEvent(marker, 'accessibilityAction', { nativeEvent: { actionName: 'decrement' } }));
  expect(screen.getByText('Heavy eyes at 17:34')).toBeTruthy();
});

test('D4 lists each deduction with its evidence and opens one', async () => {
  params({ trip: String(trip()) });
  await render(<Score />);
  expect(screen.getByText('Two alerts affected your score')).toBeTruthy();
  expect(screen.getByText('Started at 100 points')).toBeTruthy();
  await press(/^Heavy eyes/);
  expect(screen.getByText('Your eyes looked heavy. The repeated alarm sounded.')).toBeTruthy();
  await press('Close deduction');
  expect(screen.getByText('91 out of 100')).toBeTruthy();
});

test('D5 a failed save keeps the note, and retry saves it and shows the new score', async () => {
  const id = trip();
  const event = db.events(id)[1]!;
  params({ trip: String(id), event: String(event.id) });
  await render(<Alert />);
  await press(/^This was wrong/);
  await act(async () => fireEvent.changeText(screen.getByLabelText('Note (optional)'), 'sun glare'));
  const fail = jest.spyOn(db, 'disputeEvent').mockImplementationOnce(() => { throw new Error('disk'); });
  await press('Save feedback');
  expect(screen.getByText('Couldn’t save')).toBeTruthy();
  await press('Retry');
  fail.mockRestore();
  expect(screen.getByText('Score updated')).toBeTruthy();
  expect(screen.getByText('New score, was 91')).toBeTruthy();
  expect(db.events(id).find((e) => e.id === event.id)).toMatchObject({ disputed: true, note: 'sun glare' });
  expect(db.getTrip(id)!.score).toBe(97);
});

test('D6 asks for more drives before coaching, then coaches from them', async () => {
  jest.useFakeTimers().setSystemTime(T + 86400_000);
  trip();
  await render(<Coaching />);
  expect(screen.getByText('A few scored drives will help Sahi show what’s usual for you.')).toBeTruthy();
  await act(async () => { trip(); trip(); });
  expect(screen.getByText('Plan a stop before the last stretch')).toBeTruthy();
  expect(screen.getByText('Your last drive had a heavy-eyed moment.')).toBeTruthy();
  jest.useRealTimers();
});

const clip = (state: string, incidentId = 'x') => db.saveClip({
  incidentId, tripId: null, kind: 'crash', eventTime: T, size: 16_000_000,
  downloaded: state === 'downloaded' ? 16_000_000 : 0, path: state === 'downloaded' ? 'file:///x.mp4' : null, state: state as never, expiresAt: null,
});

test('D7 empty, and unit out of reach keeps the downloaded clips listed', async () => {
  useSecure.setState({ piToken: 'owner' });
  global.fetch = jest.fn().mockResolvedValue({ status: 200, ok: true, json: async () => [] }) as never;
  const view = await render(<Clips />);
  expect(screen.getByText('No clips')).toBeTruthy();
  await act(async () => view.unmount());
  global.fetch = jest.fn().mockRejectedValue(new Error('offline')) as never;
  clip('downloaded');
  await render(<Clips />);
  expect(screen.getByText('Can’t reach your Sahi unit')).toBeTruthy();
  expect(screen.getByText('On this phone')).toBeTruthy();
});

test('D7 storage full offers deleting a saved clip', async () => {
  useSettings.getState().set({ clipLimitMB: 10 });
  clip('downloaded');
  useSecure.setState({ piToken: 'owner' });
  global.fetch = jest.fn().mockResolvedValue({ status: 200, ok: true, json: async () => [] }) as never;
  await render(<Clips />);
  expect(screen.getByText('Clip storage is full')).toBeTruthy();
  await press(/Delete this clip/);
  expect(router.push).toHaveBeenCalledWith({ pathname: '/incident/[id]', params: { id: 'pi:x', remove: '1' } });
});

test.each([
  ['unavailable', 'No video in this clip'],
  ['pending', 'Video not ready yet'],
  ['unknown', 'Video not known yet'],
  ['expired', 'Clip expired'],
  ['unit', 'Download to play on this phone.'],
] as const)('D8 %s clip', async (state, text) => {
  clip(state);
  params({ id: 'pi:x' });
  await render(<Player />);
  expect(screen.getByText(text)).toBeTruthy();
});

test('D9 nothing is shared before consent, and it is asked every time', async () => {
  clip('downloaded');
  params({ id: 'pi:x' });
  await render(<Player />);
  expect(screen.getByText('Impact · 0 s')).toBeTruthy();
  for (const times of [1, 2]) {
    await press('Share clip');
    expect(Sharing.shareAsync).toHaveBeenCalledTimes(times - 1);
    await press('Agree and open share sheet');
    expect(Sharing.shareAsync).toHaveBeenCalledTimes(times);
  }
  await press('Share clip');
  await press('Keep clip private');
  expect(Sharing.shareAsync).toHaveBeenCalledTimes(2);
});

test('no sharing and no playback while driving', async () => {
  clip('downloaded');
  params({ id: 'pi:x' });
  useLive.setState({ speedKmh: 60, gpsAt: Date.now() });
  await render(<Player />);
  expect(screen.getByRole('button', { name: 'Play clip' }).props.accessibilityState.disabled).toBe(true);
  expect(screen.queryByText('Agree and open share sheet')).toBeNull();
  await act(async () => fireEvent.press(screen.getByText('Share clip')));
  expect(screen.queryByText('Agree and open share sheet')).toBeNull();
});
