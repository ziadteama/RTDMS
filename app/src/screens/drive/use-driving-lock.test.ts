import { nextLock, resetDrivingLock, UNKNOWN_UNLOCK_MS } from './use-driving-lock';

jest.mock('@/services/trips', () => ({ currentTripId: () => null }));

beforeEach(resetDrivingLock);

test('locks above 10 and unlocks below 7', () => {
  expect(nextLock(10, false, 0)).toBe(false);
  expect(nextLock(11, false, 0)).toBe(true);
  expect(nextLock(7, false, 0)).toBe(true);
  expect(nextLock(6.9, false, 0)).toBe(false);
});

test('lost speed holds the lock until the drive is over', () => {
  nextLock(50, false, 0);
  expect(nextLock(null, false, 10 * UNKNOWN_UNLOCK_MS)).toBe(true);
  resetDrivingLock();
  nextLock(50, false, 0);
  expect(nextLock(null, true, 1000)).toBe(true);
  expect(nextLock(null, true, 1000 + UNKNOWN_UNLOCK_MS)).toBe(false);
});

test('unknown speed never locks a parked phone', () => {
  expect(nextLock(null, false, 0)).toBe(false);
});
