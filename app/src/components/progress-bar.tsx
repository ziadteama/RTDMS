import { t } from '@/i18n';
import { Card } from './panel';
import { Text } from './text';
import { useEffect } from 'react';
import { View } from 'react-native';
import Animated, { Easing, ReduceMotion, cancelAnimation, useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';

import { radius, spacing, useTheme } from '@/theme';

/**
 * Time-remaining bar. Linear on purpose: it shows time passing (any other curve lies about how
 * long is left). Runs on the UI thread; restarting `key`/`durationMs` restarts it.
 */
type Timed = { durationMs: number; running: boolean; color?: string; height?: number };
function TimedBar({ durationMs, running, color, height = 8 }: Timed) {
  const { colors } = useTheme();
  const p = useSharedValue(0);
  useEffect(() => {
    if (running) {
      p.set(0);
      p.set(withTiming(1, { duration: durationMs, easing: Easing.linear, reduceMotion: ReduceMotion.Never }));
    } else cancelAnimation(p);
    return () => cancelAnimation(p);
  }, [running, durationMs, p]);
  const fill = useAnimatedStyle(() => ({ transform: [{ scaleX: p.get() }] }));
  return (
    <View style={{ height, borderRadius: radius.full, backgroundColor: colors.surfaceRaised, overflow: 'hidden' }}>
      <Animated.View style={[{ flex: 1, backgroundColor: color ?? colors.text, transformOrigin: 'left' }, fill]} />
    </View>
  );
}

type Measured = { label: string; value: number | null; max?: number; color?: string; height?: number };

export function ProgressBar(props: Timed | Measured) {
  const { colors } = useTheme();
  if ('durationMs' in props) return <TimedBar {...props} />;
  const { label, value, max = 100, color = colors.brand, height = 8 } = props;
  const valid = value !== null && Number.isFinite(value) && value >= 0 && Number.isFinite(max) && max > 0;
  return <View accessible accessibilityRole="progressbar" accessibilityLabel={label}
    accessibilityValue={valid ? { min: 0, max, now: Math.min(value, max) } : { text: t('common.unavailable') }}
    style={{ height, borderRadius: radius.full, backgroundColor: colors.surfaceRaised, overflow: 'hidden' }}>
    {valid && <View style={{ flex: 1, width: `${Math.min(1, value / max) * 100}%`, backgroundColor: color }} />}
  </View>;
}

export function StorageMeter({ usedMB, limitMB }: { usedMB: number | null; limitMB: number }) {
  const { colors } = useTheme();
  const valid = usedMB !== null && usedMB >= 0 && Number.isFinite(usedMB) && limitMB > 0 && Number.isFinite(limitMB);
  return <Card style={{ backgroundColor: colors.panel.calm.bg, gap: spacing.md }}>
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap' }}>
      <Text variant="headline" color={colors.panel.calm.fg}>{t('storage.title')}</Text>
      <Text variant="caption" color={colors.panel.calm.fg2}>{valid ? t('storage.usage', { usedMB, limitMB }) : t('common.unavailable')}</Text>
    </View>
    <ProgressBar label={t('storage.title')} value={usedMB} max={limitMB} />
    {valid && usedMB >= limitMB && <Text color={colors.panel.calm.fg}>{t('storage.full')}</Text>}
  </Card>;
}
