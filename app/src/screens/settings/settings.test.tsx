import { act, fireEvent, render, screen } from '@testing-library/react-native';

import { db } from '@/state/db';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import About from './about';
import Contacts from './contacts';
import Privacy from './privacy';
import Update from './update';
import Unit from './unit';

const mockPush = jest.fn();
const mockHealth = jest.fn();
const mockForget = jest.fn();
jest.mock('expo-router', () => ({
  router: { push: (...a: unknown[]) => mockPush(...a), back: jest.fn(), replace: jest.fn(), canGoBack: () => true },
  useFocusEffect: (fn: () => void) => jest.requireActual('react').useEffect(fn, [fn]),
}));
jest.mock('expo-sqlite/kv-store', () => ({
  __esModule: true,
  Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() },
  default: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn(), clearSync: jest.fn() },
}));
jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
const mockSms = jest.fn();
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { sendTestSms: (...a: unknown[]) => mockSms(...a) } }));
const mockInvite = jest.fn();
let mockRelay = false;
jest.mock('@/services/relay/client', () => ({ relay: {
  configured: () => mockRelay, registered: () => false, syncContacts: async () => null, invite: () => mockInvite(),
} }));
jest.mock('@/services/sos-controller', () => ({ snapshots: () => [], active: () => false }));
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('@/services/pi', () => ({ pi: () => ({ get: () => mockHealth() }) }));
jest.mock('@/pi/ble', () => ({ getBleLink: jest.fn() }));
jest.mock('@/services/privacy', () => ({ sosRunning: () => false, retryCloudDeletion: jest.fn(), deleteEverything: jest.fn() }));
jest.mock('@/services/trips-data', () => ({ applyRetention: jest.fn(), deleteAllTrips: jest.fn(), exportData: jest.fn() }));
jest.mock('@/pi/pairing', () => ({ forgetUnit: () => mockForget(), clearPairing: jest.fn() }));
jest.mock('@/services/ble-link', () => ({ useNeedsPairing: () => mockNeedsPairing }));
let mockNeedsPairing = false;

beforeEach(() => {
  jest.clearAllMocks();
  mockNeedsPairing = false;
  mockRelay = false;
  db.wipe();
  useSettings.getState().reset();
  useLive.setState({ connection: 'online', link: 'ble' });
  useSecure.getState().setContacts([{ id: 'a', name: 'Sara', phone: '+201000000001' }]);
});

it('opens Diagnostics only on the seventh tap of the version', async () => {
  await render(<About />);
  for (let i = 0; i < 6; i++) await fireEvent.press(screen.getByText('Version'));
  expect(mockPush).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Version'));
  expect(mockPush).toHaveBeenCalledWith('/diagnostics');
});

it('asks before forgetting the unit and says when it was not reached', async () => {
  useSettings.getState().set({ bleName: 'SAHI-1' });
  mockForget.mockResolvedValue('unreachable');
  await render(<Unit />);
  await fireEvent.press(screen.getByText('Forget this unit'));
  expect(mockForget).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Forget unit'));
  expect(screen.getByText(/still paired/)).toBeTruthy();
});

it('asks to pair again when the unit refuses this phone', async () => {
  mockNeedsPairing = true;
  useSettings.getState().set({ bleName: 'SAHI-1' });
  await render(<Unit />);
  await fireEvent.press(screen.getByText('Pair again'));
  expect(mockPush).toHaveBeenCalledWith('/pair');
});

it('shows the version and no update flow for a unit without the ota capability', async () => {
  mockHealth.mockResolvedValue({ software_version: '1.2.3', capabilities: ['pairing_v2'] });
  await render(<Update />);
  await act(async () => {});
  expect(screen.getByText('Current version · 1.2.3')).toBeTruthy();
  expect(screen.getByText('Updates come with your unit’s service for now.')).toBeTruthy();
  expect(screen.queryByText('Check for updates')).toBeNull();
});

it('warns before the last contact is switched off', async () => {
  await render(<Contacts />);
  await fireEvent.press(screen.getByText('Sara'));
  await fireEvent(screen.getByTestId('Active contact'), 'valueChange', false);
  expect(screen.queryByText('Switch off your last contact?')).toBeTruthy();
});

it('previews the SOS text and says which letters are left out', async () => {
  await render(<Contacts />);
  await fireEvent.press(screen.getByText('Your name in SOS messages'));
  await fireEvent.changeText(screen.getByLabelText('Your name (optional)'), 'منى');
  expect(screen.getByText(/only carry English letters/)).toBeTruthy();
  expect(screen.getByTestId('sms-preview')).toBeTruthy();
});

it('confirms before deleting saved heart rate and keeps the drive', async () => {
  const id = db.startTrip(1, false);
  db.addHr(id, 2, 70);
  await render(<Privacy />);
  await fireEvent.press(screen.getByText('Heart rate'));
  await fireEvent.press(screen.getByText('Delete saved heart rate'));
  expect(db.hr(id)).toHaveLength(1);
  await fireEvent.press(screen.getAllByText('Delete saved heart rate').at(-1)!);
  expect(screen.getByText('Heart-rate history deleted.')).toBeTruthy();
  expect(db.hr(id)).toEqual([]);
  expect(db.getTrip(id)).not.toBeNull();
});

it('shows the exact invitation and sends it only on the tap', async () => {
  mockRelay = true;
  useSettings.getState().set({ driverName: 'Ahmed' });
  useSecure.getState().setContacts([{ id: 'a', name: 'Sara', phone: '+201000000001', cloudId: 'c-a' }]);
  mockInvite.mockResolvedValue({ status: 200, contact: {
    id: 'c-a', name: 'Sara', phone_last4: '0001', status: 'invited', has_app: false,
    invite_code: 'ABCDEFGH23', invite_expires_at: new Date(Date.now() + 60_000).toISOString(),
  } });
  mockSms.mockResolvedValue('sent');
  await render(<Contacts />);
  await fireEvent.press(screen.getByText('Invite to Sahi'));
  await fireEvent.press(screen.getByLabelText('Sara'));
  await act(async () => {});
  expect(screen.getByTestId('invite-preview')).toHaveTextContent(
    'Ahmed added you as an emergency contact on Sahi. In the Sahi app choose Emergency contact and enter code ABCDEFGH23.');
  expect(screen.getByText('+201000000001')).toBeTruthy();
  expect(mockSms).not.toHaveBeenCalled();
  await act(async () => { await fireEvent.press(screen.getByText('Send text')); });
  expect(mockSms).toHaveBeenCalledTimes(1);
  expect(screen.getByText('Text handed to your network. No delivery report yet.')).toBeTruthy();
  expect(screen.queryByText('Text delivered.')).toBeNull();
});

it('shows lost SOS protection instead of an empty contact list when SecureStore is unreadable', async () => {
  useSecure.setState({ contacts: [], contactsUnavailable: true });
  const retry = jest.spyOn(useSecure.getState(), 'reloadContacts').mockReturnValue(null);
  try {
    await render(<Contacts />);
    expect(screen.getByText('SOS contacts unavailable')).toBeTruthy();
    expect(screen.queryByText('Add contact')).toBeNull();
    await fireEvent.press(screen.getByText('Try again'));
    expect(retry).toHaveBeenCalledTimes(2); // Focus and the driver's retry.
  } finally { retry.mockRestore(); }
});
