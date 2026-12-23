import { Linking } from 'react-native';
import { allClear, clearSos, command, snapshots, startSos, watchSos } from './sos-controller';

jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
const input = { id: 1, uuid: 'one', kind: 'manual' as const, seconds: 30,
  contacts: [{ id: 'a', phone: '000000000', name: '' }], fix: null };

beforeEach(() => {
  jest.useFakeTimers();
  jest.spyOn(Linking, 'openURL').mockClear().mockResolvedValue(undefined);
});
afterEach(() => {
  clearSos();
  jest.restoreAllMocks();
  jest.useRealTimers();
});

test('composer launch is unknown, Send now and expiry run once', () => {
  const seen = jest.fn();
  const stop = watchSos(seen);
  startSos(input, false);
  expect(startSos({ ...input, uuid: 'two' }, false).uuid).toBe('one');
  command('one', false);
  jest.advanceTimersByTime(10000);
  expect(Linking.openURL).toHaveBeenCalledTimes(1);
  expect(snapshots()[0]?.contacts[0]?.state).toBe('UNKNOWN');
  expect(seen).toHaveBeenCalledTimes(1);
  stop();
});

test('cancel wins, stale commands cannot send', () => {
  startSos(input, false);
  command('one', true);
  command('one', false);
  jest.advanceTimersByTime(20000);
  expect(snapshots()[0]?.stage).toBe('CANCELLED');
  expect(Linking.openURL).not.toHaveBeenCalled();
});

test('demo counts down ten seconds without a real send', () => {
  startSos(input, true);
  jest.advanceTimersByTime(9999);
  expect(snapshots()[0]?.remaining).toBe(1);
  jest.advanceTimersByTime(1);
  expect(snapshots()[0]?.stage).toBe('DISPATCHED');
  expect(Linking.openURL).not.toHaveBeenCalled();
});

test('empty unresponsive countdown uses configured delay', () => {
  startSos({ ...input, contacts: [], kind: 'unresponsive', seconds: 45 }, false);
  jest.advanceTimersByTime(45000);
  expect(snapshots()[0]?.contacts).toEqual([]);
  expect(Linking.openURL).not.toHaveBeenCalled();
});

test('the fallback all clear opens one composer and stays unknown', () => {
  startSos(input, false);
  command('one', false);
  allClear('one');
  allClear('one');
  expect(Linking.openURL).toHaveBeenCalledTimes(2);
  expect(snapshots()[0]).toMatchObject({ cleared: true, contacts: [{ clear: 'UNKNOWN' }] });
});

test('demo never composes an all clear', () => {
  startSos(input, true);
  command('one', false);
  allClear('one');
  expect(Linking.openURL).not.toHaveBeenCalled();
});

test('no all clear during a countdown', () => {
  startSos(input, false);
  expect(allClear('one')?.stage).toBe('COUNTDOWN');
  expect(Linking.openURL).not.toHaveBeenCalled();
});
