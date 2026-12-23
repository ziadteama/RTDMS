import { Platform } from 'react-native';

import { registerPush, watchPush } from './push';

// A build without google-services.json: asking for a token throws.
jest.mock('expo-notifications', () => ({
  AndroidImportance: { MAX: 5 },
  AndroidNotificationVisibility: { PUBLIC: 1 },
  setNotificationChannelAsync: jest.fn(async () => {}),
  requestPermissionsAsync: jest.fn(async () => ({ granted: true })),
  getDevicePushTokenAsync: jest.fn(async () => { throw new Error('Default FirebaseApp is not initialized'); }),
  setNotificationHandler: () => { throw new Error('no native module'); },
}));

beforeAll(() => { Object.defineProperty(Platform, 'OS', { value: 'android', configurable: true }); });

it('reports SMS only, without crashing or saving anything, when push is not set up', async () => {
  const save = jest.fn(async () => true);
  await expect(registerPush(save)).resolves.toBe(false);
  expect(save).not.toHaveBeenCalled();
  expect(() => watchPush(jest.fn(), jest.fn())()).not.toThrow();
});
