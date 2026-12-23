import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';
import { router } from 'expo-router';

import { useContact } from '@/services/contact-role';
import { useSettings } from '@/state/settings';

import Consent from './consent';
import Invite from './invite';
import Request from './request';

let mockConfigured = true;
const mockAck = jest.fn();
const mockAccept = jest.fn();
const mockDecline = jest.fn();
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
  return {
    ...actual, contactApi: { ...actual.contactApi, configured: () => mockConfigured }, acknowledge: () => mockAck(),
    acceptInvite: () => mockAccept(), declineInvite: () => mockDecline(),
  };
});

const request = (expiresAt: number) => ({
  id: 'e1', kind: 'crash' as const, status: 'active' as const, driverName: 'Mona', driverPhone: null,
  createdAt: Date.now() - 1000, locationExpiresAt: expiresAt, location: { lat: 30.5, lon: 31.2, at: null }, onIt: false,
});

beforeEach(() => {
  mockConfigured = true;
  mockAck.mockReset();
  mockAccept.mockReset();
  mockDecline.mockReset();
  jest.mocked(router.push).mockClear();
  jest.mocked(router.replace).mockClear();
  useContact.setState({ invite: '', problem: null });
  useSettings.getState().reset();
});

it('says the contact role is not available without the cloud service', async () => {
  mockConfigured = false;
  await render(<Invite />);
  expect(screen.getByText('Not available yet')).toBeTruthy();
  expect(screen.queryByText('Continue')).toBeNull();
});

it('takes the short code however it is typed and goes to consent without using it', async () => {
  await render(<Invite />);
  await fireEvent.changeText(screen.getByLabelText('Invitation code'), 'short');
  await fireEvent.press(screen.getByText('Continue'));
  expect(screen.getByText(/isn’t a Sahi code/)).toBeTruthy();
  expect(router.push).not.toHaveBeenCalled();
  await fireEvent.changeText(screen.getByLabelText('Invitation code'), 'abcde-fgh 23');
  await fireEvent.press(screen.getByText('Continue'));
  expect(useContact.getState().invite).toBe('ABCDEFGH23');
  expect(router.push).toHaveBeenCalledWith('/contact/consent');
  expect(mockAccept).not.toHaveBeenCalled();
});

it.each([['expired', /has expired/], ['wrong', /doesn’t work/], ['wait', /Too many tries/]] as const)(
  'shows the %s refusal where the code is typed', async (problem, text) => {
    useContact.setState({ invite: 'ABCDEFGH23', problem });
    await render(<Invite />);
    expect(screen.getByText(text)).toBeTruthy();
  });

it('uses the code only after consent, and sends a refused one back to be corrected', async () => {
  useContact.setState({ invite: 'ABCDEFGH23' });
  mockAccept.mockResolvedValue('expired');
  await render(<Consent />);
  expect(mockAccept).not.toHaveBeenCalled();
  await fireEvent.press(screen.getByText('Agree and open inbox'));
  expect(useContact.getState().problem).toBe('expired');
  expect(router.replace).toHaveBeenCalledWith('/contact/invite');
});

it('declines on the service and claims it only once confirmed', async () => {
  useContact.setState({ invite: 'ABCDEFGH23' });
  mockDecline.mockResolvedValueOnce('offline').mockResolvedValueOnce('declined');
  await render(<Consent />);
  await fireEvent.press(screen.getByText('Decline'));
  expect(screen.queryByText('Invitation declined')).toBeNull();
  await fireEvent.press(screen.getByText('Decline'));
  expect(screen.getByText('Invitation declined')).toBeTruthy();
});

it('calls the driver only with a shared number and says so when there is none', async () => {
  const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
  useContact.setState({ requests: [request(Date.now() + 60_000)], inbox: 'ready' });
  const view = await render(<Request />);
  expect(screen.getByText(/hasn’t shared their number/)).toBeTruthy();
  expect(screen.queryByText('Call driver')).toBeNull();
  await view.unmount();
  useContact.setState({ requests: [{ ...request(Date.now() + 60_000), driverPhone: '+201555555555' }] });
  await render(<Request />);
  await fireEvent.press(screen.getByText('Call driver'));
  expect(open).toHaveBeenCalledWith('tel:+201555555555');
  open.mockRestore();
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
