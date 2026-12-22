import type { AlertPattern } from '@/pi/types';

/** A filled surface with its own text colors (warnings, SOS, calm). */
export type Fill = { bg: string; fg: string; fg2: string };

/**
 * Headlights: cards on ink with thin gaps. Color belongs to the car, the driving path and the
 * warnings; everything else is neutral. Fixed light/dark pairs rather than Material You: the theme
 * is a user setting (dark-first for night driving), and warnings must look the same on every phone.
 */
export type Palette = {
  /** The ink behind every card, in both themes. Text placed straight on it uses `onInk`. */
  background: string;
  onInk: string;
  onInkMuted: string;
  surface: string;
  surfaceRaised: string;
  separator: string;
  text: string;
  textSecondary: string;
  textTertiary: string;
  /** Primary action: inverted neutral, not a brand hue. */
  action: string;
  onAction: string;
  /** Severity scale, index-aligned with fusion's AlertPattern, readable as text on a card. */
  alert: Record<AlertPattern, string>;
  /** Text/icon color on a surface filled with `alert`. */
  onAlert: Record<AlertPattern, string>;
  /** Full warning panels: the same in both themes. */
  panel: Record<Exclude<AlertPattern, 'none'> | 'sos' | 'calm', Fill>;
  /** The green path and the line of the drive on it. */
  path: { band: string; low: string; line: string };
  tile: { strong: Fill; soft: Fill };
  /** Switched-on controls. */
  brand: string;
  car: { body: string; light: string; dark: string; tyre: string };
  /** Not connected / no data: a state, so it gets a token too. */
  unknown: string;
  scrim: string;
};

const WARNINGS = {
  short_beep: { bg: '#FFD23F', fg: '#1D1600', fg2: '#463800' },
  repeated: { bg: '#FF8A3C', fg: '#1F0B00', fg2: '#451C00' },
  continuous: { bg: '#CF1F1F', fg: '#FFFFFF', fg2: '#FFE9E6' },
  max: { bg: '#9C0016', fg: '#FFFFFF', fg2: '#FFE5E5' },
  sos: { bg: '#C3081F', fg: '#FFFFFF', fg2: '#FFE5E5' },
} as const;

const SHARED = {
  background: '#080C0B',
  onInk: '#F2F7F5',
  onInkMuted: '#B9C6C2',
  tile: {
    strong: { bg: '#0F6F6A', fg: '#FFFFFF', fg2: '#FFFFFF' },
    soft: { bg: '#C9F2DB', fg: '#10201D', fg2: '#10201D' },
  },
} as const;

/** The car with no unit behind it: same car, color drained. */
export const CAR_OFF = { body: '#9AA8A4', light: '#B6C1BE', dark: '#74827E' } as const;
export const CAR_INK = '#10201D';

const dark: Palette = {
  ...SHARED,
  surface: '#171E1C',
  surfaceRaised: '#25302D',
  separator: '#2B3633',
  text: '#F2F7F5',
  textSecondary: '#A7B7B2',
  textTertiary: '#93A49F',
  action: '#F2F7F5',
  onAction: '#10201D',
  alert: { none: '#4FD3A0', short_beep: '#FFD23F', repeated: '#FF9D5C', continuous: '#FF9D98', max: '#FF8F89' },
  onAlert: { none: '#06251A', short_beep: '#1D1600', repeated: '#1F0B00', continuous: '#2A0504', max: '#2A0504' },
  panel: { ...WARNINGS, calm: { bg: '#1D3A30', fg: '#F2F7F5', fg2: '#BCD0C9' } },
  path: { band: '#1C9A63', low: '#157C4F', line: '#F2F7F5' },
  brand: '#4FD3A0',
  car: { body: '#35B6AD', light: '#63D2C8', dark: '#1F8D86', tyre: '#3A4A46' },
  unknown: '#93A49F',
  scrim: 'rgba(0,0,0,0.72)',
};

const light: Palette = {
  ...SHARED,
  surface: '#FFFFFF',
  surfaceRaised: '#EEF1EF',
  separator: '#E3E8E5',
  text: '#10201D',
  textSecondary: '#52625E',
  textTertiary: '#5C6B67',
  action: '#10201D',
  onAction: '#FFFFFF',
  alert: { none: '#157C4F', short_beep: '#7A5C00', repeated: '#A34A00', continuous: '#B3141C', max: '#9C0016' },
  onAlert: { none: '#FFFFFF', short_beep: '#FFFFFF', repeated: '#FFFFFF', continuous: '#FFFFFF', max: '#FFFFFF' },
  panel: { ...WARNINGS, calm: { bg: '#DCEFE6', fg: '#10201D', fg2: '#3F524D' } },
  path: { band: '#35CF8A', low: '#1FB574', line: '#10201D' },
  brand: '#0F6F6A',
  car: { body: '#35B6AD', light: '#63D2C8', dark: '#1F8D86', tyre: CAR_INK },
  unknown: '#5C6B67',
  scrim: 'rgba(0,0,0,0.5)',
};

export const palettes = { dark, light } as const;
export type Scheme = keyof typeof palettes;
