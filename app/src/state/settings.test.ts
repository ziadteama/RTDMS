import { DEFAULT_SETTINGS, type EyeCalibration, useSettings } from './settings';

const mockStore = new Map<string, string>();

jest.mock('expo-sqlite/kv-store', () => ({
  Storage: {
    getItemSync: jest.fn((k: string) => mockStore.get(k) ?? null),
    setItemSync: jest.fn((k: string, v: string) => mockStore.set(k, v)),
    removeItemSync: jest.fn((k: string) => mockStore.delete(k)),
    clearSync: jest.fn(() => mockStore.clear()),
  },
}));

describe('useSettings store - eyeCalibration', () => {
  beforeEach(() => {
    mockStore.clear();
    useSettings.getState().reset();
  });

  it('defaults to null', () => {
    expect(useSettings.getState().eyeCalibration).toBeNull();
  });

  it('updates eyeCalibration via setEyeCalibration action and set', () => {
    const cal: EyeCalibration = {
      closedRatio: 0.38,
      earOpen: 0.29,
      earClosed: 0.11,
      snr: 46.2,
      quality: 'good',
      at: 1795189202400,
      syncedAt: null,
    };

    useSettings.getState().setEyeCalibration(cal);
    expect(useSettings.getState().eyeCalibration).toEqual(cal);

    useSettings.getState().set({ eyeCalibration: null });
    expect(useSettings.getState().eyeCalibration).toBeNull();
  });

  it('resets eyeCalibration to null on reset()', () => {
    const cal: EyeCalibration = {
      closedRatio: 0.38,
      earOpen: 0.29,
      earClosed: 0.11,
      snr: 46.2,
      quality: 'good',
      at: 1795189202400,
      syncedAt: 1795189205000,
    };

    useSettings.getState().setEyeCalibration(cal);
    expect(useSettings.getState().eyeCalibration).not.toBeNull();

    useSettings.getState().reset();
    expect(useSettings.getState().eyeCalibration).toBeNull();
  });

  it('whitelists eyeCalibration in merge and filters out obsolete fields', () => {
    const cal: EyeCalibration = {
      closedRatio: 0.35,
      earOpen: 0.3,
      earClosed: 0.1,
      snr: 40,
      quality: 'good',
      at: 1234567,
      syncedAt: null,
    };

    const persistOptions = (
      useSettings as unknown as {
        persist: {
          getOptions: () => {
            merge: (persisted: unknown, current: unknown) => unknown;
          };
        };
      }
    ).persist.getOptions();

    const persisted = {
      eyeCalibration: cal,
      obsoleteField: 'should_be_dropped',
      theme: 'light',
    };

    const current = { ...DEFAULT_SETTINGS };
    const merged = persistOptions.merge(persisted, current) as typeof DEFAULT_SETTINGS & {
      obsoleteField?: string;
    };

    expect(merged.eyeCalibration).toEqual(cal);
    expect(merged.theme).toBe('light');
    expect(merged.obsoleteField).toBeUndefined();
  });
});

describe('useSettings store - BLE pairing', () => {
  beforeEach(() => {
    mockStore.clear();
    useSettings.getState().reset();
  });

  it('defaults bleName and bleDeviceId to null and resets them', () => {
    expect(useSettings.getState().bleName).toBeNull();
    expect(useSettings.getState().bleDeviceId).toBeNull();
    useSettings.getState().set({ bleName: 'RTDMS-Pi', bleDeviceId: 'AA:BB' });
    useSettings.getState().reset();
    expect(useSettings.getState().bleName).toBeNull();
    expect(useSettings.getState().bleDeviceId).toBeNull();
  });

  it('keeps persisted bleName and bleDeviceId through merge', () => {
    const { merge } = (
      useSettings as unknown as {
        persist: { getOptions: () => { merge: (p: unknown, c: unknown) => Record<string, unknown> } };
      }
    ).persist.getOptions();
    const merged = merge({ bleName: 'RTDMS-Pi', bleDeviceId: 'AA:BB', token: 'x' }, { ...DEFAULT_SETTINGS });
    expect(merged.bleName).toBe('RTDMS-Pi');
    expect(merged.bleDeviceId).toBe('AA:BB');
    expect(merged.token).toBeUndefined();
  });
});

test('trip HR consent defaults on for old installs and persists an opt-out', () => {
  useSettings.getState().reset();
  const merge = useSettings.persist.getOptions().merge!;
  expect(merge({}, useSettings.getState()).saveTripHeartRate).toBe(true);
  useSettings.getState().set({ saveTripHeartRate: false });
  const stored = JSON.parse(mockStore.get('sahi.settings')!);
  expect(stored.state.saveTripHeartRate).toBe(false);
  expect(merge(stored.state, useSettings.getState()).saveTripHeartRate).toBe(false);
});

test('crash countdown defaults to 30 seconds', () => {
  expect(DEFAULT_SETTINGS.sosCountdownSeconds).toBe(30);
});

test.each([[45, 30], [60, 60], [30, 30]])('migrates a v1 countdown of %i to %i once', async (old, expected) => {
  mockStore.set('sahi.settings', JSON.stringify({ version: 1, state: { sosCountdownSeconds: old } }));
  await useSettings.persist.rehydrate();
  expect(useSettings.getState().sosCountdownSeconds).toBe(expected);
  expect(JSON.parse(mockStore.get('sahi.settings')!).version).toBe(3);

  useSettings.getState().set({ sosCountdownSeconds: 45 });
  await useSettings.persist.rehydrate();
  expect(useSettings.getState().sosCountdownSeconds).toBe(45);
});

test.each([1, 2])('turns off an automatic call saved by a v%i store', async (version) => {
  mockStore.set('sahi.settings', JSON.stringify({ version, state: { callTarget: 'ambulance' } }));
  await useSettings.persist.rehydrate();
  expect(useSettings.getState().callTarget).toBe('off');
  expect(JSON.parse(mockStore.get('sahi.settings')!).version).toBe(3);

  useSettings.getState().set({ sosCountdownSeconds: 45 });
  await useSettings.persist.rehydrate();
  expect(useSettings.getState().sosCountdownSeconds).toBe(45);
});
