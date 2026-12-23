import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { cancelCall, runEmergency, STAGE_TWO_DELAY_MS } from './emergency';

const mockCall = jest.fn(async (_number: string, _speaker: boolean) => {});
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { call: (n: string, s: boolean) => mockCall(n, s), cancel: jest.fn() } }));
jest.mock('react-native/Libraries/Utilities/Platform', () => ({ __esModule: true, default: { OS: 'android', select: (o: Record<string, unknown>) => o.android ?? o.default } }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('expo-router', () => ({ router: { push: jest.fn() } }));
jest.mock('expo-location', () => ({ getForegroundPermissionsAsync: async () => ({ granted: false }), getLastKnownPositionAsync: async () => null, getCurrentPositionAsync: async () => null, Accuracy: {} }));
jest.mock('./alerts', () => ({ speak: jest.fn() }));
jest.mock('./trips', () => ({ currentTripId: () => null }));
jest.mock('./incident-delivery', () => ({ incidentClientId: () => 'test', incidentQueue: { enqueue: jest.fn(), flush: jest.fn() } }));
jest.mock('./sos-channels', () => ({ startSosChannels: () => ({ stop: jest.fn() }) }));
jest.mock('@/state/db', () => ({ db: { getIncident: () => ({ kind: 'crash', t: 1, outcome: 'pending' }), saveIncident: jest.fn(), incidents: () => [] } }));

const run = async (id: number) => {
  const done = runEmergency(id, () => {});
  await jest.advanceTimersByTimeAsync(2000);
  return async () => {
    await jest.advanceTimersByTimeAsync(STAGE_TWO_DELAY_MS);
    await done;
  };
};

beforeEach(() => {
  jest.useFakeTimers();
  mockCall.mockClear();
  useSettings.setState({ demo: false, callTarget: 'contact' });
  useSecure.setState({ contacts: [{ id: 'a', name: 'Test', phone: '+200000000000' }] as never });
});
afterEach(() => jest.useRealTimers());

test('calls the first contact on speaker, only after the cancel window', async () => {
  const finish = await run(1);
  expect(mockCall).not.toHaveBeenCalled();
  await finish();
  expect(mockCall).toHaveBeenCalledWith('+200000000000', true);
});

test('"Cancel call" and the "No call" setting stop the call', async () => {
  const finish = await run(2);
  cancelCall(2);
  await finish();
  useSettings.setState({ callTarget: 'off' });
  await (await run(3))();
  expect(mockCall).not.toHaveBeenCalled();
});

test('demo mode never calls anyone', async () => {
  useSettings.setState({ demo: true });
  await (await run(4))();
  expect(mockCall).not.toHaveBeenCalled();
});
