import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';

import { useContact } from '@/services/contact-role';
import { useSettings } from '@/state/settings';

import Request from './request';
import Verify from './verify';

let mockConfigured = true;
const mockAck = jest.fn();
jest.mock('expo-router', () => ({
  router: { push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => true },
  useFocusEffect: () => {},
  useLocalSearchParams: () => ({ id: 'e1' }),
}));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('expo-secure-store', () => ({ getItem: () => null, setItem: jest.fn(), deleteItemAsync: jest.fn(async () => {}) }));
jest.mock('expo-symbols', () => ({ SymbolView: () => null }));
jest.mock('@/services/contact-role', () => {
  const actual = jest.requireActual('@/services/contact-role');
  return { ...actual, contactApi: { ...actual.contactApi, configured: () => mockConfigured }, acknowledge: () => mockAck() };
});

const request = (expiresAt: number) => ({
  id: 'e1', kind: 'crash' as const, status: 'active' as const, driverName: 'Mona', driverPhone: null,
  createdAt: Date.now() - 1000, locationExpiresAt: expiresAt, location: { lat: 30.5, lon: 31.2, at: null }, onIt: false,
});

beforeEach(() => {
  mockConfigured = true;
  mockAck.mockReset();
  useSettings.getState().reset();
});

it('says the contact role is not available without the cloud service', async () => {
  mockConfigured = false;
  await render(<Verify />);
  expect(screen.getByText('Not available yet')).toBeTruthy();
  expect(screen.queryByText('Send code')).toBeNull();
});

it('never calls or opens maps by itself and does not claim an unsent acknowledgement', async () => {
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
  mockAck.mockResolvedValue(false);
  useContact.setState({ requests: [request(Date.now() + 60_000)], inbox: 'ready' });
  await render(<Request />);
  expect(open).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('I’m on it'));
  expect(screen.getByText(/Not sent/)).toBeTruthy();
  expect(screen.queryByText('You’re on it')).toBeNull();
  await fireEvent.press(screen.getByText('Open Maps'));
  expect(open).toHaveBeenCalledWith('geo:30.5,31.2?q=30.5,31.2');
});

it('hides an expired location', async () => {
  useContact.setState({ requests: [request(Date.now() - 1)], inbox: 'ready' });
  await render(<Request />);
  expect(screen.getByText('Location expired')).toBeTruthy();
  expect(screen.queryByText(/30\.50000/)).toBeNull();
  expect(screen.queryByText('Open Maps')).toBeNull();
});
