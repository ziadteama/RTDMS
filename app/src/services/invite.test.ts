import { nextLock, resetDrivingLock } from '@/screens/drive/use-driving-lock';
import { useSettings } from '@/state/settings';

import { inviteText, sendInvite, useInvites } from './invite';

const mockSend = jest.fn();
let mockSos = false;
jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: { sendTestSms: (...a: unknown[]) => mockSend(...a) } }));
jest.mock('./sos-controller', () => ({ snapshots: () => (mockSos ? [{}] : []), active: () => true }));

const sara = { id: 'a', name: 'Sara', phone: '+201000000001' };
const state = () => useInvites.getState().byPhone[sara.phone];

beforeEach(() => {
  mockSend.mockReset();
  mockSos = false;
  resetDrivingLock();
  useInvites.setState({ byPhone: {} });
  useSettings.getState().reset();
});

it('is one plain text with no link, whatever the driver is called', () => {
  expect(inviteText('Ahmed', 'ABCDEFGH23')).toBe(
    'Ahmed added you as an emergency contact on Sahi. In the Sahi app choose Emergency contact and enter code ABCDEFGH23.');
  for (const name of [undefined, 'Driver', 'منى', 'Abdelrahman '.repeat(8)]) {
    const text = inviteText(name, 'ABCDEFGH23');
    expect(text.length).toBeLessThanOrEqual(160);
    expect(text).toMatch(/^[A-Za-z0-9 .'-]+$/);
    expect(text).toContain('enter code ABCDEFGH23.');
  }
});

it.each(['delivered', 'sent', 'failed', 'unknown'])('reports only what Android said: %s', async (result) => {
  useSettings.getState().set({ driverName: 'Ahmed' });
  mockSend.mockResolvedValue(result);
  await sendInvite(sara, 'ABCDEFGH23');
  expect(mockSend).toHaveBeenCalledWith(sara.phone, inviteText('Ahmed', 'ABCDEFGH23'));
  expect(state()).toBe(result);
});

it('does not claim a send that threw', async () => {
  mockSend.mockRejectedValue(new Error('gone'));
  await sendInvite(sara, 'ABCDEFGH23');
  expect(state()).toBe('unknown');
});

it('sends nothing during an SOS, while driving, or in demo mode', async () => {
  mockSos = true;
  await sendInvite(sara, 'ABCDEFGH23');
  expect(state()).toBe('blocked');
  mockSos = false;
  nextLock(60, false, Date.now());
  await sendInvite(sara, 'ABCDEFGH23');
  expect(state()).toBe('blocked');
  resetDrivingLock();
  useSettings.getState().set({ demo: true });
  await sendInvite(sara, 'ABCDEFGH23');
  expect(mockSend).not.toHaveBeenCalled();
});
