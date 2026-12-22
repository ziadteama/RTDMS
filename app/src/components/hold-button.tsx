import * as Haptics from 'expo-haptics';
import { useEffect } from 'react';
import { Pressable, View } from 'react-native';
import Animated, {
  Easing,
  ReduceMotion,
  cancelAnimation,
  useAnimatedProps,
  useAnimatedReaction,
  useAnimatedStyle,
  useSharedValue,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Circle } from 'react-native-svg';
import { scheduleOnRN } from 'react-native-worklets';

import { radius, spacing, useTheme } from '@/theme';

import { Text } from './text';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);
const RING = 2 * Math.PI * 47;
const DISC = 88;

/**
 * Hold-to-confirm (gestures skill): the fill grows LINEARLY while held — it shows time passing —
 * and snaps back fast with ease-out on early release. Fires once when the fill completes, from a
 * UI-thread reaction, so a mis-tap in a moving car cannot start an SOS.
 *
 * `ReduceMotion.Never` is required: under the phone's reduce-motion setting `withTiming` would
 * otherwise jump to the end at once, and a single tap would count as a full hold.
 */
export function HoldButton({
  label,
  hint,
  shortHint,
  shape,
  holdMs = 2000,
  onComplete,
}: {
  label: string;
  hint: string;
  /** Shown next to the label when the label already says "hold". */
  shortHint?: string;
  /** `wide` while driving, `round` on the parked screen. */
  shape: 'wide' | 'round';
  holdMs?: number;
  onComplete: () => void;
}) {
  const { colors } = useTheme();
  const progress = useSharedValue(0);

  useAnimatedReaction(
    () => progress.get() >= 1,
    (done, was) => {
      if (done && !was) {
        scheduleOnRN(onComplete);
        progress.set(0);
      }
    },
  );
  useEffect(() => () => cancelAnimation(progress), [progress]);

  const fill = useAnimatedStyle(() => ({ transform: [{ scaleX: progress.get() }] }));
  const ring = useAnimatedProps(() => ({ strokeDashoffset: RING * (1 - progress.get()) }));

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={hint}
      onPressIn={() => {
        if (process.env.EXPO_OS !== 'web') void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
        progress.set(withTiming(1, { duration: holdMs * (1 - progress.get()), easing: Easing.linear, reduceMotion: ReduceMotion.Never }));
      }}
      onPressOut={() => {
        if (progress.get() < 1)
          progress.set(withTiming(0, { duration: 150, easing: Easing.bezier(0.23, 1, 0.32, 1), reduceMotion: ReduceMotion.Never }));
      }}
      // a long press must not also count as a tap anywhere else
      delayLongPress={holdMs * 2}
    >
      {shape === 'round' ? (
        <View style={{ alignItems: 'center', gap: spacing.sm, width: 108 }}>
          <View style={{ width: DISC, height: DISC, borderRadius: radius.full, backgroundColor: colors.action, alignItems: 'center', justifyContent: 'center' }}>
            <Svg width={100} height={100} style={{ position: 'absolute', left: -6, top: -6, transform: [{ rotate: '-90deg' }] }}>
              <AnimatedCircle cx={50} cy={50} r={47} fill="none" stroke={colors.panel.continuous.bg} strokeWidth={6} strokeDasharray={`${RING} ${RING}`} animatedProps={ring} />
            </Svg>
            <Text variant="headline" color={colors.onAction}>
              {label}
            </Text>
          </View>
          <Text variant="caption" tone="secondary" align="center">
            {hint}
          </Text>
        </View>
      ) : (
        <View
          style={{
            minHeight: 88,
            borderRadius: radius.lg,
            borderCurve: 'continuous',
            backgroundColor: '#2A3532',
            overflow: 'hidden',
            flexDirection: 'row',
            flexWrap: 'wrap',
            alignItems: 'center',
            alignContent: 'center',
            justifyContent: 'center',
            columnGap: spacing.md,
            padding: spacing.md,
          }}
        >
          <Animated.View
            style={[{ position: 'absolute', top: 0, bottom: 0, start: 0, end: 0, backgroundColor: colors.panel.continuous.bg, transformOrigin: 'left' }, fill]}
          />
          <Text variant="title" color="#FFFFFF" style={{ fontSize: 25, lineHeight: 30 }}>
            {label}
          </Text>
          <Text color="#FFFFFF">{shortHint ?? hint}</Text>
        </View>
      )}
    </Pressable>
  );
}
