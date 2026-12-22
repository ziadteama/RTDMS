import { useState } from 'react';
import { View } from 'react-native';
import Svg, { Circle, Path, Rect, Text as SvgText } from 'react-native-svg';

import { useT } from '@/i18n';
import { font, spacing, useTheme } from '@/theme';
import { usualRange } from '@/trips/moments';
import { formatWeek } from '@/utils/format';

import { Text } from './text';

const HEIGHT = 124;
const PAD = 30;

/**
 * Weekly safety score on the same green path as a drive: the band is the driver's own usual range
 * (lowest to highest earlier week), so this week reads as in, above or below it. Weeks without a
 * scored trip leave a gap in the line.
 */
export function WeekChart({ weeks }: { weeks: { week: number; score: number | null }[] }) {
  const t = useT();
  const { colors } = useTheme();
  const [w, setW] = useState(0);
  const usual = usualRange(weeks);
  const scores = weeks.flatMap((p) => (p.score === null ? [] : [p.score]));
  if (!scores.length) return null;
  const lo = Math.min(...scores);
  const span = Math.max(8, Math.max(...scores) - lo);
  const y = (v: number) => 24 + (HEIGHT - 48) * (1 - (v - lo) / span);
  const x = (i: number) => PAD + ((w - PAD * 2) * i) / (weeks.length - 1);
  const last = weeks.length - 1;
  let d = '';
  weeks.forEach((p, i) => {
    if (p.score !== null) d += `${i > 0 && weeks[i - 1]!.score !== null ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.score).toFixed(1)}`;
  });
  const label = `${t('trips.weekly')}: ${weeks.map((p) => `${formatWeek(p.week)} ${p.score ?? '—'}`).join(', ')}`;
  return (
    <View accessible accessibilityRole="image" accessibilityLabel={label} style={{ gap: spacing.xs }}>
      <View style={{ height: HEIGHT }} onLayout={(e) => setW(Math.round(e.nativeEvent.layout.width))}>
        {w > 0 ? (
          <Svg width={w} height={HEIGHT}>
            {usual ? <Rect x={0} width={w} y={y(usual.hi) - 6} height={y(usual.lo) - y(usual.hi) + 12} fill={colors.path.band} /> : null}
            <Path d={d} fill="none" stroke={colors.path.line} strokeWidth={3.5} strokeLinecap="round" strokeLinejoin="round" />
            {weeks.map((p, i) =>
              p.score === null || i === last ? null : <Circle key={p.week} cx={x(i)} cy={y(p.score)} r={6} fill={colors.surface} stroke={colors.path.line} strokeWidth={3} />,
            )}
            {weeks[last]!.score !== null ? (
              <>
                <Circle cx={x(last)} cy={y(weeks[last]!.score)} r={17} fill={colors.panel.short_beep.bg} stroke={colors.path.line} strokeWidth={3.5} />
                <SvgText x={x(last)} y={y(weeks[last]!.score) + 6} textAnchor="middle" fontFamily={font.bold} fontSize={17} fill={colors.panel.short_beep.fg}>
                  {String(weeks[last]!.score)}
                </SvgText>
              </>
            ) : null}
          </Svg>
        ) : null}
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: spacing.xl }}>
        <Text variant="caption" tone="secondary">
          {formatWeek(weeks[0]!.week)}
        </Text>
        {usual ? (
          <Text variant="caption" tone="secondary">
            {t('week.range', { lo: usual.lo, hi: usual.hi })}
          </Text>
        ) : null}
      </View>
    </View>
  );
}

/** A thin trend line (heart rate over a trip). */
export function Sparkline({ points, height = 64 }: { points: number[]; height?: number }) {
  const { colors } = useTheme();
  const [w, setW] = useState(0);
  if (points.length < 2) return null;
  const min = Math.min(...points);
  const span = Math.max(1, Math.max(...points) - min);
  // about 80 points is all a phone-wide line can show
  const step = Math.ceil(points.length / 80);
  const kept = points.filter((_, i) => i % step === 0);
  const d = kept.map((p, i) => `${((w * i) / Math.max(1, kept.length - 1)).toFixed(1)} ${(3 + (height - 6) * (1 - (p - min) / span)).toFixed(1)}`).join('L');
  return (
    <View style={{ height }} onLayout={(e) => setW(Math.round(e.nativeEvent.layout.width))}>
      {w > 0 ? (
        <Svg width={w} height={height}>
          <Path d={`M${d}`} fill="none" stroke={colors.path.line} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
        </Svg>
      ) : null}
    </View>
  );
}
