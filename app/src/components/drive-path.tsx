import { memo, useState } from 'react';
import { View } from 'react-native';
import Svg, { Circle, G, Path, Rect } from 'react-native-svg';

import { useTheme } from '@/theme';
import type { Moment, Pose } from '@/trips/moments';

export const PATH_HEIGHT = 124;
/** The drive starts and ends a little inside the card. */
export const PATH_EDGE = 0.05;
export const PATH_SPAN = 0.9;
const DEPTH = { short_beep: 34, repeated: 46, continuous: 52, max: 56 } as const;
const SEVERITY = { short_beep: 1, repeated: 2, continuous: 3, max: 4 } as const;
/** Closer glyphs than this would cover each other; the milder one is left out (the dip still shows). */
const MIN_GAP = 20;

function Mark({ pose, color }: { pose: Pose; color: string }) {
  const s = { fill: 'none', stroke: color, strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;
  if (pose === 'away') return <Path {...s} d="M-5 0H5M1.5-3.5L5 0 1.5 3.5" />;
  if (pose === 'drowsy') return <Path {...s} d="M-6-1.5Q0 4 6-1.5M-4 2.2l-1.3 1.8M0 3.2v2.3M4 2.2l1.3 1.8" />;
  if (pose === 'phone')
    return (
      <>
        <Rect {...s} x={-3.6} y={-6} width={7.2} height={12} rx={1.8} />
        <Path {...s} d="M-.8 3.4h1.6" />
      </>
    );
  return <Path {...s} strokeWidth={2.4} d="M0-6V1M0 5.4v.1" />;
}

/** An alert: the color is the alarm it raised, the sign is why. */
export function MomentGlyph({ moment, size = 34 }: { moment: Pick<Moment, 'pose' | 'pattern'>; size?: number }) {
  const { colors } = useTheme();
  const fill = colors.panel[moment.pattern];
  return (
    <Svg width={size} height={size} viewBox="-17 -17 34 34" aria-hidden>
      <Circle r={14} fill={fill.bg} stroke={colors.path.line} strokeWidth={3} />
      <Mark pose={moment.pose} color={fill.fg} />
    </Svg>
  );
}

/**
 * The drive as a line on a green path. It leaves the path only where an alert was saved, deeper for
 * a stronger alarm. The gentle wave is style, not data.
 */
export const DrivePath = memo(function DrivePath({ moments, seed = 0 }: { moments: Moment[]; seed?: number }) {
  const { colors } = useTheme();
  const [w, setW] = useState(0);
  return (
    <View style={{ height: PATH_HEIGHT }} onLayout={(e) => setW(Math.round(e.nativeEvent.layout.width))} aria-hidden importantForAccessibility="no-hide-descendants" accessibilityElementsHidden>
      {w > 0 ? <Drawing w={w} moments={moments} seed={seed} colors={colors} /> : null}
    </View>
  );
});

function Drawing({ w, moments, seed, colors }: { w: number; moments: Moment[]; seed: number; colors: ReturnType<typeof useTheme>['colors'] }) {
  const x = (at: number) => w * (PATH_EDGE + PATH_SPAN * at);
  const mid = (X: number) => 42 + Math.sin((X / w) * 7 + seed) * 9;
  const dips = moments.map((m) => ({ x: x(m.at), d: DEPTH[m.pattern] }));
  const y = (X: number) => mid(X) + dips.reduce((deep, p) => Math.max(deep, p.d * Math.exp(-(((X - p.x) / 13) ** 2))), 0);
  const xs: number[] = [];
  for (let X = 0; X <= w + 3; X += 3) xs.push(X);
  const line = (f: (X: number) => number, at: number[]) => at.map((X) => `${X.toFixed(1)} ${f(X).toFixed(1)}`).join('L');
  const area = (a: number, b: number) => `M${line((X) => mid(X) + a, xs)}L${line((X) => mid(X) + b, [...xs].reverse())}Z`;
  const inner = xs.filter((X) => X >= x(0) && X <= x(1));

  // strongest first, then drop any glyph that would sit on one already kept
  const shown: Moment[] = [];
  for (const m of [...moments].sort((a, b) => SEVERITY[b.pattern] - SEVERITY[a.pattern] || b.t - a.t))
    if (shown.every((s) => Math.abs(x(s.at) - x(m.at)) >= MIN_GAP)) shown.push(m);

  return (
    <Svg width={w} height={PATH_HEIGHT}>
      <Path fill={colors.path.band} d={area(-25, 25)} />
      <Path fill={colors.path.low} d={area(15, 25)} />
      <Path fill="none" stroke={colors.path.line} strokeWidth={3.5} strokeLinecap="round" d={`M${line(y, inner)}`} />
      {[0, 1].map((at) => (
        <Circle key={at} r={5} cx={x(at)} cy={y(x(at))} fill={colors.path.line} />
      ))}
      {shown.map((m) => (
        <G key={m.id} x={x(m.at)} y={mid(x(m.at)) + DEPTH[m.pattern]}>
          <Circle r={13} fill={colors.panel[m.pattern].bg} stroke={colors.path.line} strokeWidth={3} />
          <Mark pose={m.pose} color={colors.panel[m.pattern].fg} />
        </G>
      ))}
    </Svg>
  );
}
