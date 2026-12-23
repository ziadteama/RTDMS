import { useState, type ReactNode } from 'react';
import { View } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';

import { PATH_EDGE, PATH_SPAN } from '@/components/drive-path';
import { Text } from '@/components/text';
import { radius, spacing, touch, useTheme } from '@/theme';

const clamp = (v: number) => Math.min(1, Math.max(0, v));
/** Letting go this close to an event lands on it. */
const SNAP = 0.05;

/**
 * A draggable time marker over whatever `children` draws, with a track under it. For a screen
 * reader it steps from event to event (`stops`, 0…1).
 */
export function Scrubber({ at, onChange, stops = [], from, to, label, valueText, edge = PATH_EDGE, span = PATH_SPAN, children }: {
  at: number;
  onChange: (at: number) => void;
  stops?: number[];
  from: string;
  to: string;
  label: string;
  valueText: string;
  edge?: number;
  span?: number;
  children?: ReactNode;
}) {
  const { colors } = useTheme();
  const [w, setW] = useState(0);

  const place = (x: number) => (w ? clamp((x / w - edge) / span) : at);
  const snap = (v: number) => {
    const near = stops.reduce<number | null>((a, s) => (a === null || Math.abs(s - v) < Math.abs(a - v) ? s : a), null);
    return near !== null && Math.abs(near - v) <= SNAP ? near : v;
  };
  const step = (dir: 1 | -1) => {
    const all = [0, ...stops, 1].sort((a, b) => a - b);
    onChange(dir > 0 ? (all.find((s) => s > at + 1e-6) ?? 1) : (all.reverse().find((s) => s < at - 1e-6) ?? 0));
  };

  // sideways only, so the page still scrolls and the system back swipe still works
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
        accessibilityLabel={label}
        accessibilityValue={{ text: valueText }}
        accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
        onAccessibilityAction={(e) => step(e.nativeEvent.actionName === 'increment' ? 1 : -1)}
        onLayout={(e) => setW(e.nativeEvent.layout.width)}
      >
        {children}
        <View style={{ height: touch.min, justifyContent: 'center' }}>
          <View style={{ height: spacing.xs, marginHorizontal: `${edge * 100}%`, borderRadius: radius.full, backgroundColor: colors.separator }} />
          <View style={{ position: 'absolute', start: `${(edge + span * at) * 100}%`, marginStart: -spacing.md, width: spacing.xl, height: spacing.xl, borderRadius: radius.full, backgroundColor: colors.text }} />
        </View>
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: spacing.gutter }}>
          <Text variant="caption" tone="secondary">{from}</Text>
          <Text variant="caption" tone="secondary">{to}</Text>
        </View>
      </View>
    </GestureDetector>
  );
}
