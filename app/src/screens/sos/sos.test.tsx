import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { router } from 'expo-router';
import { BackHandler, Linking } from 'react-native';
import type { SosContact, SosSnapshot } from '@modules/sahi-native';

import Index from '@/app/index';
import { EmergencySection } from '@/screens/settings/emergency-section';
import { useSettings } from '@/state/settings';

import AllClear from './all-clear';
import Call from './call';
import Countdown from './countdown';
import DeliveryScreen from './delivery';
import Recovered from './recovered';

const mockRows: SosSnapshot[] = [];
const mockNative = {
  currentSos: () => JSON.stringify(mockRows),
  cancelSos: jest.fn((uuid: string) => JSON.stringify([{ ...mockRows[0]!, uuid, stage: 'CANCELLED' }])),
  sendSosNow: jest.fn(() => JSON.stringify(mockRows)),
  allClearSos: jest.fn(() => JSON.stringify([{ ...mockRows[0]!, cleared: true }])),
  retrySos: jest.fn(() => JSON.stringify(mockRows)),
  locationOff: jest.fn(() => false),
  openLocationSettings: jest.fn(),
  setShowOverLock: jest.fn(),
  canUseFullScreen: () => true,
  call: jest.fn(),
};
jest.mock('@modules/sahi-native', () => ({
  __esModule: true,
  get default() { return mockNative; },
  addSahiListener: () => null,
}));
jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), replace: jest.fn(), navigate: jest.fn(), canGoBack: () => true, dismissTo: jest.fn() },
  Redirect: ({ href }: { href: unknown }) => {
    const { Text } = jest.requireActual<typeof import('react-native')>('react-native');
    return <Text>redirect {JSON.stringify(href)}</Text>;
  },
  useLocalSearchParams: () => ({}),
  useIsFocused: () => true,
}));
jest.mock('@/services/emergency', () => ({
  ...jest.requireActual<object>('@/services/emergency'),
  control: (uuid: string, cancel: boolean) => JSON.parse(cancel ? mockNative.cancelSos(uuid) : mockNative.sendSosNow())[0],
  sendAllClear: () => mockNative.allClearSos(),
  announceCountdown: jest.fn(),
  startedHere: () => true,
  optionalCall: jest.fn(),
}));
jest.mock('expo-sqlite/kv-store', () => ({
  __esModule: true,
  default: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn(), clearSync: jest.fn() },
}));
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('@/state/db', () => ({ getIncident: () => null, addIncident: () => 1, updateIncident: jest.fn(), addIncidentEvent: jest.fn() }));

const contact = (state: SosContact['state'], over: Partial<SosContact> = {}): SosContact =>
  ({ id: 'a', name: 'Mona', phone: '+201000004567', state, tried: true, ...over });
const set = (over: Partial<SosSnapshot> = {}) => {
  mockRows.splice(0, mockRows.length, { uuid: 'u1', id: 1, kind: 'crash', trigger: 0, deadline: 30_000, remaining: 0,
    stage: 'DISPATCHED', contacts: [contact('SENT')], ...over });
};
beforeEach(() => {
  jest.clearAllMocks();
  mockNative.locationOff.mockReturnValue(false);
  useSettings.getState().reset();
  set();
});

it('C4 opens the dialler and never places a call', async () => {
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
  await render(<Call />);
  expect(open).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Call 123'));
  expect(open).toHaveBeenCalledWith('tel:123');
  expect(mockNative.call).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Back to Drive'));
  expect(router.dismissTo).toHaveBeenCalledWith('/');
});

it('C1 swallows back, shows over the lock screen, and cancels on I’m OK', async () => {
  const back = jest.spyOn(BackHandler, 'addEventListener');
  set({ stage: 'COUNTDOWN', kind: 'manual', remaining: 10_000, deadline: 10_000 });
  await render(<Countdown />);
  expect(screen.getByText('Sending SOS')).toBeTruthy();
  expect(back.mock.calls.at(-1)?.[1]({} as never)).toBe(true);
  expect(mockNative.setShowOverLock).toHaveBeenCalledWith(true);
  await fireEvent.press(screen.getByText('I’m OK'));
  expect(mockNative.cancelSos).toHaveBeenCalledWith('u1');
});

it('C1 without contacts says nobody will be messaged and offers the call instead', async () => {
  set({ stage: 'COUNTDOWN', kind: 'manual', remaining: 10_000, contacts: [] });
  await render(<Countdown />);
  expect(screen.getByText('You have no emergency contacts, so nobody will be messaged.')).toBeTruthy();
  expect(screen.getByText('Call for help')).toBeTruthy();
  expect(screen.queryByText('Send now')).toBeNull();
});

it('C2 shows only the phone row and says so when the cloud path is not set up', async () => {
  await render(<DeliveryScreen />);
  expect(screen.getByText('Help requested')).toBeTruthy();
  expect(screen.getByText('Phone SMS')).toBeTruthy();
  expect(screen.queryByText('Sahi SMS')).toBeNull();
  expect(screen.queryByText('App alert')).toBeNull();
  expect(screen.getByText(/aren’t set up in this version/)).toBeTruthy();
  expect(screen.getByText('No delivery report yet.')).toBeTruthy();
});

it('C2 never calls an unknown result sent', async () => {
  set({ contacts: [contact('UNKNOWN')] });
  await render(<DeliveryScreen />);
  expect(screen.getByText('Delivery status unknown')).toBeTruthy();
  expect(screen.queryByText('Sent')).toBeNull();
  expect(screen.queryByText(/Retry for/)).toBeNull();
});

it('C2 offers retry only for a definite failure, and all clear only after confirming', async () => {
  set({ contacts: [contact('SENT', { id: 'b', name: 'Ali', phone: '+201000000001' }), contact('FAILED')] });
  await render(<DeliveryScreen />);
  expect(screen.getByText('One contact not reached')).toBeTruthy();
  await fireEvent.press(screen.getByText('Retry for Mona'));
  expect(mockNative.retrySos).toHaveBeenCalledWith('u1', 'a');
  await fireEvent.press(screen.getByText('I’m OK now'));
  expect(mockNative.allClearSos).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Send all clear'));
  expect(mockNative.allClearSos).toHaveBeenCalled();
});

it.each([
  ['QUEUED', 'Sending all clear'],
  ['SENT', 'All clear sent'],
  ['FAILED', 'All clear not sent'],
  ['UNKNOWN', 'All clear status unknown'],
] as const)('C3 reports a %s all clear honestly', async (clear, title) => {
  set({ cleared: true, contacts: [contact('SENT', { clear })] });
  await render(<AllClear />);
  expect(screen.getAllByText(title).length).toBeGreaterThan(0);
});

it('C5 does not claim an SOS was sent without evidence', async () => {
  set({ contacts: [contact('UNKNOWN')] });
  await render(<Recovered />);
  expect(screen.queryByText('SOS was already sent')).toBeNull();
});

it('E5 turns crash detection off only after confirming', async () => {
  await render(<EmergencySection />);
  await fireEvent.press(screen.getByText('Crash detection'));
  expect(useSettings.getState().crashDetection).toBe(true);
  await fireEvent.press(screen.getByText('Turn off crash detection'));
  expect(useSettings.getState().crashDetection).toBe(false);
  expect(screen.getByText('Off · You can still hold for SOS.')).toBeTruthy();
});

it('E5 says when device Location is off and opens its settings', async () => {
  mockNative.locationOff.mockReturnValue(true);
  await render(<EmergencySection />);
  await act(async () => {});
  await fireEvent.press(screen.getByText('Turn on location'));
  expect(mockNative.openLocationSettings).toHaveBeenCalled();
});

it('accepts the first touch before release and dismisses via the unguarded index', async () => {
  set({ stage: 'COUNTDOWN', kind: 'manual', remaining: 10_000, deadline: 10_000 });
  await render(<Countdown />);
  const ok = screen.getByRole('button', { name: 'I’m OK' });
  await fireEvent(ok, 'pressIn');
  expect(mockNative.cancelSos).toHaveBeenCalledTimes(1);
  expect(router.dismissTo).toHaveBeenCalledWith('/');
  expect(router.back).not.toHaveBeenCalled();
  await fireEvent.press(ok);
  expect(mockNative.cancelSos).toHaveBeenCalledTimes(1);
});

it('an SOS result with unavailable contacts gives the protection warning', async () => {
  set({ contacts: [], contactsUnavailable: true });
  await render(<DeliveryScreen />);
  expect(screen.getByText('SOS contacts could not be read. Call for help if you can.')).toBeTruthy();
  expect(screen.queryByText(/You have no emergency contacts/)).toBeNull();
});

it('the index reached after leaving an SOS routes a driver to Drive', async () => {
  useSettings.getState().set({ onboarded: true, role: 'driver' });
  set({ stage: 'CANCELLED' });
  await render(<Index />);
  expect(screen.getByText('redirect "/live"')).toBeTruthy();
});
