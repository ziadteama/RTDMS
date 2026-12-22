import { useSecure } from './secure';

const mockStore = new Map<string, string>();

jest.mock('expo-secure-store', () => ({
  getItem: jest.fn((k: string) => mockStore.get(k) ?? null),
  setItem: jest.fn((k: string, v: string) => {
    mockStore.set(k, v);
  }),
  deleteItemAsync: jest.fn(async (k: string) => {
    mockStore.delete(k);
  }),
}));

describe('Pi token', () => {
  beforeEach(() => {
    mockStore.clear();
    useSecure.getState().wipe();
  });

  it('is stored under sahi.pi_token in the secure store and cleared by wipe()', () => {
    useSecure.getState().setPiToken('k3Jx9mQ2pL7vN4wR8tY1');
    expect(useSecure.getState().piToken).toBe('k3Jx9mQ2pL7vN4wR8tY1');
    expect(JSON.parse(mockStore.get('sahi.pi_token')!)).toBe('k3Jx9mQ2pL7vN4wR8tY1');
    useSecure.getState().wipe();
    expect(useSecure.getState().piToken).toBeNull();
    expect(mockStore.has('sahi.pi_token')).toBe(false);
  });
});
