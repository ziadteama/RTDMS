import { useState } from 'react';
import { View } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';

import { DrivePath, PATH_EDGE, PATH_HEIGHT, PATH_SPAN } from '@/components/drive-path';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { spacing, useTheme } from '@/theme';
import type { Moment } from '@/trips/moments';

const clamp = (v: number) => Math.min(1, Math.max(0, v));
/** Letting go this close to an alert lands on it. */
const SNAP = 0.05;

/** The drive's path with a cursor that follows the finger. For a screen reader it steps from alert to alert. */
export function Scrubber({ moments, seed, at, onChange, from, to, valueText }: {
  moments: Moment[];
  seed: number;
  at: number;
  onChange: (at: number) => void;
  from: string;
  to: string;
  valueText: string;
}) {
  const t = useT();
  const { colors } = useTheme();
  const [w, setW] = useState(0);

  const place = (x: number) => (w ? clamp((x / w - PATH_EDGE) / PATH_SPAN) : at);
  const snap = (v: number) => {
    const near = moments.reduce<Moment | null>((a, m) => (!a || Math.abs(m.at - v) < Math.abs(a.at - v) ? m : a), null);
    return near && Math.abs(near.at - v) <= SNAP ? near.at : v;
  };
  const step = (dir: 1 | -1) => {
    const stops = [0, ...moments.map((m) => m.at), 1];
    onChange(dir > 0 ? (stops.find((s) => s > at + 1e-6) ?? 1) : ([...stops].reverse().find((s) => s < at - 1e-6) ?? 0));
  };

  // sideways only, so the details below still scroll and the system back swipe still works
  const pan = Gesture.Pan()
    .runOnJS(true)
    .activeOffsetX([-8, 8])
    .failOffsetY([-12, 12])
    .onUpdate((e) => onChange(place(e.x)))
    .onEnd((e) => onChange(snap(place(e.x))));
  const tap = Gesture.Tap()
    .runOnJS(true)
    .onEnd((e) => onChange(snap(place(e.x))));

  return (
    <GestureDetector gesture={Gesture.Race(pan, tap)}>
      <View
        accessible
        accessibilityRole="adjustable"
        accessibilityLabel={t('trip.scrub')}
        accessibilityValue={{ text: valueText }}
        accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
        onAccessibilityAction={(e) => step(e.nativeEvent.actionName === 'increment' ? 1 : -1)}
        onLayout={(e) => setW(e.nativeEvent.layout.width)}
        style={{ paddingBottom: spacing.md }}
      >
        <DrivePath moments={moments} seed={seed} />
        <View
          pointerEvents="none"
          style={{ position: 'absolute', top: 4, height: PATH_HEIGHT - 8, width: 2, marginStart: -1, start: `${(PATH_EDGE + PATH_SPAN * at) * 100}%`, backgroundColor: colors.path.line }}
        />
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: spacing.gutter }}>
          <Text variant="caption" tone="secondary">
            {from}
          </Text>
          <Text variant="caption" tone="secondary">
            {to}
          </Text>
        </View>
      </View>
    </GestureDetector>
  );
}
