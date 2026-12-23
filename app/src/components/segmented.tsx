import { Pressable, View } from 'react-native';
import Animated, { cubicBezier, useReducedMotion } from 'react-native-reanimated';

import { motion, radius, spacing, touch, useTheme } from '@/theme';

import { Text } from './text';

/**
 * A setting with two or three short values: all of them stay visible, one tap changes it. The
 * choices drop under the label when a large system font leaves no room beside it.
 */
export function Segmented<T extends string>({ label, value, options, onChange, disabled }: {
  label: string;
  value: T | null;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  const { colors } = useTheme();
  const reduced = useReducedMotion();
  const index = options.findIndex((o) => o.value === value);
  return (
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', columnGap: spacing.md, rowGap: spacing.sm, paddingHorizontal: spacing.gutter, paddingVertical: spacing.sm, opacity: disabled ? 0.45 : 1 }}>
      <Text style={{ flexGrow: 1 }}>{label}</Text>
      <View accessibilityRole="radiogroup" accessibilityLabel={label} style={{ flexDirection: 'row', maxWidth: '100%', flexGrow: 1, padding: spacing.xs, borderRadius: radius.md, borderCurve: 'continuous', backgroundColor: colors.surfaceRaised }}>
        <View style={{ flex: 1 }}>
          {index >= 0 ? (
            <Animated.View
              style={{
                position: 'absolute', top: 0, bottom: 0, start: 0, width: `${100 / options.length}%`, borderRadius: radius.md - 3, borderCurve: 'continuous', backgroundColor: colors.action,
                transform: [{ translateX: `${index * 100}%` }], transitionProperty: 'transform', transitionDuration: reduced ? 0 : motion.base, transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1),
              }}
            />
          ) : null}
          <View style={{ flexDirection: 'row' }}>
            {options.map((o, i) => (
              <Pressable
                key={o.value}
                onPress={() => onChange(o.value)}
                disabled={disabled}
                accessibilityRole="radio"
                accessibilityLabel={o.label}
                accessibilityState={{ checked: i === index, disabled: !!disabled }}
                style={{ flexGrow: 1, flexBasis: 0, minWidth: touch.min, minHeight: touch.min, paddingHorizontal: 3, alignItems: 'center', justifyContent: 'center' }}
              >
                <Text variant="body" align="center" color={i === index ? colors.onAction : colors.textSecondary}>
                  {o.label}
                </Text>
              </Pressable>
            ))}
          </View>
        </View>
      </View>
    </View>
  );
}
