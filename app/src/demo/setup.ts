import { useSettings } from '@/state/settings';

export const setupDemo = {
  pairing: 'paired',
  calibration: 'good',
  test: 'unknown',
} as const;

export const useSetupDemo = () => useSettings(s => s.demo ? setupDemo : null);
