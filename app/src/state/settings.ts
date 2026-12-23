import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

import { emergencySettings, type SosCountdownSeconds } from './emergency-settings';
import { kv } from './storage';

export const DEFAULT_BASE_URL = 'http://10.42.0.1:8080';

export type ThemeSetting = 'dark' | 'light' | 'system';
export type Units = 'kmh' | 'mph';
export type Vibration = 'off' | 'light' | 'strong';
/** Who the phone calls (on speaker) after the messages; 'off' = messages only. */
export type CallTarget = 'contact' | 'ambulance' | 'off';

export type EyeCalibration = {
  closedRatio: number;
  earOpen: number;
  earClosed: number;
  snr: number;
  quality: 'good' | 'fair' | 'poor';
  at: number;
  syncedAt: number | null;
  samplesOpen?: number;
  samplesClosed?: number;
};

/** App-side settings only. Detection thresholds live on the Pi (GET / PUT /settings). */
export type Settings = {
  consentedAt: number | null;
  onboarded: boolean;
  theme: ThemeSetting;
  units: Units;
  baseUrl: string;
  demo: boolean;
  paused: boolean;
  saveTripHeartRate: boolean;
  sound: boolean;
  volume: number;
  vibration: Vibration;
  crashDetection: boolean;
  /** Siren + strobe + over the lock screen during a crash / unresponsive countdown. */
  crashAlarm: boolean;
  /** The alarm asks "Are you OK?" and listens for a spoken answer (microphone, on-device). */
  voiceCheck: boolean;
  callTarget: CallTarget;
  emergencyNumber: string;
  sosCountdownSeconds: SosCountdownSeconds;
  relayUrl?: string;
  relayKey?: string;
  driverName?: string;
  eyeCalibration: EyeCalibration | null;
  /** Advertised BLE name of the paired unit (QR `B`); null = no Bluetooth pairing. The token is in useSecure. */
  bleName: string | null;
  /** Remembered peripheral id from the last BLE connect. */
  bleDeviceId: string | null;
};

export const DEFAULT_SETTINGS: Settings = {
  consentedAt: null,
  onboarded: false,
  theme: 'dark',
  units: 'kmh',
  baseUrl: DEFAULT_BASE_URL,
  demo: false,
  paused: false,
  saveTripHeartRate: true,
  sound: true,
  volume: 1,
  vibration: 'strong',
  crashDetection: true,
  crashAlarm: true,
  voiceCheck: true,
  callTarget: 'contact',
  emergencyNumber: '123',
  sosCountdownSeconds: 45,
  relayUrl: undefined,
  relayKey: undefined,
  driverName: 'Driver',
  eyeCalibration: null,
  bleName: null,
  bleDeviceId: null,
};

type SettingsStore = Settings & {
  set: (patch: Partial<Settings>) => void;
  setEyeCalibration: (eyeCalibration: EyeCalibration | null) => void;
  reset: () => void;
};

export const useSettings = create<SettingsStore>()(
  persist(
    (set) => ({
      ...DEFAULT_SETTINGS,
      set: (patch) => {
        const { emergencyNumber: _number, sosCountdownSeconds: _seconds, ...rest } = patch;
        set({ ...rest, ...emergencySettings(patch) });
      },
      setEyeCalibration: (eyeCalibration) => set({ eyeCalibration }),
      reset: () => set(DEFAULT_SETTINGS),
    }),
    {
      name: 'sahi.settings', version: 2, storage: createJSONStorage(() => kv),
      // Version 1 stored 'ambulance' while no call was ever placed. Now it is a real call, so ask again.
      migrate: (persisted, version) => (version < 2 ? { ...(persisted as object), callTarget: DEFAULT_SETTINGS.callTarget } : persisted) as SettingsStore,
      // Load only current settings, ignoring obsolete persisted fields.
      merge: (persisted, current) => ({
        ...current,
        ...Object.fromEntries(Object.entries((persisted ?? {}) as Record<string, unknown>)
          .filter(([key]) => Object.hasOwn(DEFAULT_SETTINGS, key) && !['emergencyNumber', 'sosCountdownSeconds'].includes(key))),
        ...emergencySettings((persisted ?? {}) as Record<string, unknown>),
      }),
    },
  ),
);
