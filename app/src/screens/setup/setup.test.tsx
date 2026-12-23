import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { router } from 'expo-router';
import { PermissionsAndroid, Platform } from 'react-native';

import { setBleLinkForTest } from '@/pi/ble';
import { FakeBleLink } from '@/pi/ble/fake-link';
import { requestBlePermissions } from '@/pi/ble/permissions';
import type { PairingGatt } from '@/pi/ble/types';
import { permission } from '@/services/permissions';
import { useSecure } from '@/state/secure';
import { relay } from '@/services/relay/client';
import { useSettings } from '@/state/settings';

import Consent from './consent';
import EmergencyContacts from './emergency-contacts';
import KeepRunning from './keep-running';
import { Pair } from './pair';
import { egyptianMobile } from './phone-numbers';
import { resumeRoute, saveStep } from './progress';
import RoleChoice from './role';
import { sendTest } from './send-test';
import TestMessage from './test-message';

const mockKv = new Map<string, string>();
jest.mock('expo-sqlite/kv-store', () => ({
  Storage: {
    getItemSync: (k: string) => mockKv.get(k) ?? null,
    setItemSync: (k: string, v: string) => mockKv.set(k, v),
    removeItemSync: (k: string) => mockKv.delete(k),
    clearSync: () => mockKv.clear(),
  },
}));
jest.mock('expo-secure-store', () => ({ getItem: jest.fn(() => null), setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('expo-crypto', () => ({ randomUUID: () => 'new-contact' }));
jest.mock('expo-camera', () => ({ CameraView: () => null, useCameraPermissions: () => [{ granted: false, canAskAgain: true }, jest.fn()] }));
jest.mock('expo-intent-launcher', () => ({ ActivityAction: {}, startActivityAsync: jest.fn(async () => {}) }));
jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => false },
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({}),
}));
jest.mock('@/pi/ble/permissions', () => ({ requestBlePermissions: jest.fn(async () => true), hasBlePermissions: jest.fn(async () => false) }));
const mockSendSms = jest.fn();
jest.mock('@modules/sahi-native', () => ({
  __esModule: true,
  default: { sendTestSms: (...a: unknown[]) => mockSendSms(...a), batteryUnrestricted: () => false },
}));
const mockContactInfo = new Map<string, { id: string; lastTest: { result: string } | null }>();
jest.mock('@/state/db', () => ({
  db: {
    contact: (id: string) => mockContactInfo.get(id) ?? null,
    saveContact: (info: { id: string; lastTest: { result: string } | null }) => {
      mockContactInfo.set(info.id, info);
      require('@/state/db-api').bump();
    },
  },
}));

const mona = { id: 'c1', name: 'Mona', phone: '+201000000001' };

beforeEach(() => {
  jest.clearAllMocks();
  mockKv.clear();
  mockContactInfo.clear();
  useSettings.getState().reset();
  useSecure.getState().wipe();
});

describe('A1, A2 and resuming', () => {
  it('sends a contact to the contact path, without driver steps', async () => {
    await render(<RoleChoice />);
    await fireEvent.press(screen.getByText('I’m an emergency contact'));
    expect(useSettings.getState().role).toBe('contact');
    expect(router.push).toHaveBeenCalledWith('/contact/invite');
    expect(useSettings.getState().consentedAt).toBeNull();
  });

  it('discloses heart rate saving and the cloud before recording consent', async () => {
    await render(<Consent />);
    expect(screen.getByText(/Heart rate is saved on this phone by default/)).toBeTruthy();
    // No cloud service in this build: only the phone's own text is used, and that is what it says.
    expect(screen.getByText(/Your phone texts your location/)).toBeTruthy();
    const cloud = jest.spyOn(relay, 'configured').mockReturnValue(true);
    await screen.rerender(<Consent />);
    expect(screen.getByText(/removed within 24 hours/)).toBeTruthy();
    cloud.mockRestore();
    await fireEvent.press(screen.getByText('Agree and continue'));
    expect(useSettings.getState().consentedAt).not.toBeNull();
    expect(router.push).toHaveBeenCalledWith('/permissions');
  });

  it('continues where an interrupted setup stopped, and only then', async () => {
    expect(resumeRoute()).toBeNull();
    useSettings.getState().set({ consentedAt: 1 });
    expect(resumeRoute()).toBe('/permissions');
    saveStep('/connect');
    await render(<RoleChoice />);
    expect(router.push).toHaveBeenCalledWith('/connect');
    useSettings.getState().set({ onboarded: true });
    expect(resumeRoute()).toBeNull();
  });
});

describe('A3 permissions', () => {
  it('calls a refusal blocked only when Android will not ask again', async () => {
    const os = Platform.OS;
    Platform.OS = 'android';
    jest.spyOn(Platform, 'Version', 'get').mockReturnValue(34);
    const ask = jest.spyOn(PermissionsAndroid, 'requestMultiple');
    const answer = (v: string) => ask.mockResolvedValueOnce({ 'android.permission.SEND_SMS': v } as never);
    answer(PermissionsAndroid.RESULTS.DENIED);
    expect(await permission('sms', true)).toBe('undetermined');
    answer(PermissionsAndroid.RESULTS.NEVER_ASK_AGAIN);
    expect(await permission('sms', true)).toBe('denied');
    Platform.OS = os;
    jest.restoreAllMocks();
  });
});

describe('A4 keep running', () => {
  it('never claims what Android did not report', async () => {
    await render(<KeepRunning />);
    await fireEvent.press(screen.getByText('I’ve done both'));
    expect(screen.getByText('Android reports that battery saving is still on for Sahi.')).toBeTruthy();
  });
});

describe('A5 pairing', () => {
  let link: FakeBleLink;
  const unit = (pairing: object): PairingGatt => ({
    read: async (c) => (c === 'pairing' ? pairing : { seq: 1, ok: false, reason: 'wrong_code' }),
    write: async () => {},
    close: async () => {},
  });
  const open = { contract: 1, state: 'unowned', window_open: true, seconds_left: 30 };

  beforeEach(() => {
    link = new FakeBleLink();
    link.handlers.open = () => unit(open);
    setBleLinkForTest(link);
    jest.mocked(requestBlePermissions).mockResolvedValue(true);
  });
  afterEach(() => setBleLinkForTest(null));

  const press = async (text: string) => {
    await fireEvent.press(screen.getByText(text));
    await act(async () => {});
  };
  const start = async () => {
    await render(<Pair onDone={jest.fn()} />);
    await press('I pressed the button');
  };

  it('offers the code once the unit is found, and maps a wrong code to its screen', async () => {
    await start();
    expect(screen.getByText('Your unit is ready to pair')).toBeTruthy();
    await press('Type code');
    await fireEvent.changeText(screen.getByPlaceholderText('Enter code'), 'ABCD');
    await press('Pair unit');
    expect(screen.getByText('Enter the 16 letters and numbers on the label.')).toBeTruthy();
    useSecure.getState().setPiToken(null);
  });

  it.each([
    ['Unit belongs to another phone', { ...open, state: 'owned' }],
    ['Your unit needs an update', { contract: 2 }],
  ])('shows "%s"', async (title, pairing) => {
    link.handlers.open = () => unit(pairing);
    await start();
    expect(screen.getByText(title)).toBeTruthy();
    expect(useSecure.getState().piToken).toBeNull();
  });

  it('shows Bluetooth off and a blocked permission', async () => {
    link.radio = false;
    await start();
    expect(screen.getByText('Turn on Bluetooth')).toBeTruthy();
    await screen.unmount();
    jest.mocked(requestBlePermissions).mockResolvedValue(false);
    await start();
    expect(screen.getByText('Nearby devices is blocked')).toBeTruthy();
  });

  it('ends with "no unit" or "time ran out" after a minute', async () => {
    jest.useFakeTimers();
    link.nearby = [];
    await start();
    await act(async () => jest.advanceTimersByTimeAsync(61_000));
    expect(screen.getByText('Can’t find your Sahi unit')).toBeTruthy();
    link.nearby = [{ id: 'u', name: 'RTDMS-Pi', rssi: -40 }];
    link.handlers.open = () => unit({ ...open, window_open: false, seconds_left: 0 });
    await press('Try again');
    await press('I pressed the button');
    await act(async () => jest.advanceTimersByTimeAsync(61_000));
    expect(screen.getByText('Pairing time ran out')).toBeTruthy();
    jest.useRealTimers();
  });

  it('runs on demo data only after seven taps for the team', async () => {
    await render(<Pair onDone={jest.fn()} />);
    for (let i = 0; i < 7; i++) await fireEvent.press(screen.getByTestId('pair-art'));
    expect(useSettings.getState().demo).toBe(true);
    expect(screen.getByText('Demo mode. No unit is connected.')).toBeTruthy();
  });
});

describe('A7 contacts', () => {
  it.each([
    ['01012345678', '+201012345678'],
    ['+20 115 000 0000', '+201150000000'],
    ['00201212345678', '+201212345678'],
    ['01312345678', null],
    ['+14155550100', null],
    ['0101234567', null],
  ])('%s -> %s', (raw, phone) => expect(egyptianMobile(raw)).toBe(phone));

  it('refuses an incomplete number and stores a good one', async () => {
    await render(<EmergencyContacts />);
    await fireEvent.press(screen.getByText('Add contact'));
    await fireEvent.changeText(screen.getByLabelText('Name'), 'Mona');
    await fireEvent.changeText(screen.getByLabelText('Phone number'), '+20 100');
    await fireEvent.press(screen.getByText('Save contact'));
    expect(screen.getByText('Enter a full Egyptian mobile number.')).toBeTruthy();
    expect(useSecure.getState().contacts).toHaveLength(0);
    await fireEvent.changeText(screen.getByLabelText('Phone number'), '01000000001');
    await fireEvent.press(screen.getByText('Save contact'));
    expect(useSecure.getState().contacts).toEqual([{ id: 'new-contact', name: 'Mona', phone: '+201000000001', active: true }]);
    expect(screen.getByText('Test message')).toBeTruthy();
    expect(mockSendSms).not.toHaveBeenCalled();
  });
});

describe('A8 test message', () => {
  beforeEach(() => useSecure.getState().setContacts([mona]));
  const tap = async (text: string) => {
    await fireEvent.press(screen.getByText(text));
    await act(async () => {});
  };

  it('sends only on a tap and says delivered only on a delivery report', async () => {
    mockSendSms.mockResolvedValue('delivered');
    await render(<TestMessage />);
    expect(mockSendSms).not.toHaveBeenCalled();
    await tap('Send test');
    expect(mockSendSms).toHaveBeenCalledTimes(1);
    expect(mockSendSms).toHaveBeenCalledWith(mona.phone, expect.stringContaining('only a test'));
    expect(screen.getByText('Test delivered')).toBeTruthy();
    expect(mockContactInfo.get('c1')!.lastTest!.result).toBe('delivered');
  });

  it.each([
    ['sent', 'Test delivery not confirmed'],
    ['unknown', 'Test delivery not confirmed'],
    ['failed', 'Test message not sent'],
  ])('a %s report shows "%s"', async (result, title) => {
    mockSendSms.mockResolvedValue(result);
    await render(<TestMessage />);
    await tap('Send test');
    expect(screen.getByText(title)).toBeTruthy();
    expect(screen.queryByText('Test delivered')).toBeNull();
  });

  it('shows sending until the phone answers', async () => {
    mockSendSms.mockReturnValue(new Promise(() => {}));
    await render(<TestMessage />);
    await tap('Send test');
    expect(screen.getByText('Sending test')).toBeTruthy();
  });

  it('sends nothing in demo mode and says so', async () => {
    useSettings.getState().set({ demo: true });
    await render(<TestMessage />);
    expect(screen.getByText('Demo mode. No message is sent.')).toBeTruthy();
    await act(async () => sendTest(mona));
    expect(mockSendSms).not.toHaveBeenCalled();
    expect(mockContactInfo.size).toBe(0);
  });
});
