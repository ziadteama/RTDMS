import type { TextStyle } from 'react-native';

/** 4-pt grid. Row gap < group gap < section gap. */
export const spacing = {
  xxs: 2,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  /** Inside edge of a card. */
  gutter: 20,
  xl: 24,
  xxl: 32,
  xxxl: 48,
} as const;

export const radius = {
  /** Chart bars, small previews. */
  sm: 12,
  /** Fields, notices, selected rows. */
  md: 16,
  /** Buttons and segments. */
  control: 16,
  /** Cards and full panels. */
  lg: 20,
  full: 9999,
} as const;

/** Small fixed sizes: legend dots, timeline tracks, hairline-plus lines. */
export const size = { dot: 10, dotLarge: 12, line: 2, track: 20, trackLabel: 18 } as const;

/** Minimum touch target (Material 48 dp). */
export const touch = { min: 48, large: 64, huge: 96 } as const;

/** Outfit, two weights. Custom fonts are picked by family name, so no style sets fontWeight. */
export const font = { regular: 'Outfit-Regular', bold: 'Outfit-Bold' } as const;

/**
 * Type ramp sized for a phone in a dashboard mount: read at arm's length, at a glance.
 * Words are bold, numbers are large and regular; numbers use tabular figures so they don't jitter.
 */
export const type = {
  state: { fontFamily: font.bold, fontSize: 56, lineHeight: 58, letterSpacing: -1.4 },
  title: { fontFamily: font.bold, fontSize: 25, lineHeight: 30, letterSpacing: -0.5 },
  headline: { fontFamily: font.bold, fontSize: 18, lineHeight: 23 },
  body: { fontFamily: font.regular, fontSize: 15, lineHeight: 21 },
  label: { fontFamily: font.bold, fontSize: 15, lineHeight: 21 },
  caption: { fontFamily: font.regular, fontSize: 13, lineHeight: 18 },
  metric: { fontFamily: font.regular, fontSize: 38, lineHeight: 42, letterSpacing: -0.8, fontVariant: ['tabular-nums'] },
  metricSmall: { fontFamily: font.regular, fontSize: 20, lineHeight: 26, fontVariant: ['tabular-nums'] },
  figure: { fontFamily: font.regular, fontSize: 52, lineHeight: 56, letterSpacing: -1.4, fontVariant: ['tabular-nums'] },
  countdown: { fontFamily: font.regular, fontSize: 104, lineHeight: 112, letterSpacing: -3, fontVariant: ['tabular-nums'] },
} as const satisfies Record<string, TextStyle>;

export type TypeVariant = keyof typeof type;

/** Durations (ms) and springs. Springs are critically damped-ish: no bounce for show. */
export const motion = {
  fast: 150,
  base: 250,
  slow: 400,
  /** The drive's own card sliding into place when a trip opens. */
  openSpring: { damping: 29, stiffness: 230, mass: 1 },
  /** Max-alert pulse period. */
  pulse: 700,
} as const;

/** Height the floating tab bar takes above the bottom safe area; tab screens pad their end by it. */
export const TAB_BAR = { height: 64, margin: 14, space: 92 } as const;
