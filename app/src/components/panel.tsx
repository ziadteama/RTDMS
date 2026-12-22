import { StatusBar } from 'expo-status-bar';
import { useIsFocused } from 'expo-router';
import { useContext, useState, type ReactNode } from 'react';
import { Pressable, View, type StyleProp, type ViewStyle } from 'react-native';
import { SafeAreaInsetsContext } from 'react-native-safe-area-context';

import { radius, spacing, touch, useTheme } from '@/theme';

import { Car, CAR_RATIO, type Face } from './car';
import { Icon, type IconName } from './icon';
import { Text } from './text';

const NO_INSETS = { top: 0, bottom: 0, left: 0, right: 0 };
/** Safe area, or zero where there is no provider (component tests). */
export const useInsets = () => useContext(SafeAreaInsetsContext) ?? NO_INSETS;

/** Content that is not a list still sits in a card: nothing but headers goes straight on the ink. */
export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const { colors } = useTheme();
  return (
    <View style={[{ backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', padding: spacing.gutter, gap: spacing.lg }, style]}>
      {children}
    </View>
  );
}

/** Status bar icons for a screen whose own panel reaches the top edge. Only the visible screen sets it. */
export function PanelStatusBar({ dark }: { dark: boolean }) {
  return useIsFocused() ? <StatusBar style={dark ? 'dark' : 'light'} /> : null;
}

/** Fills the space it is given with the car, never wider than the panel. */
export function CarStage({ face, tyre, pulse, style }: { face: Face; tyre?: string; pulse?: boolean; style?: StyleProp<ViewStyle> }) {
  const [box, setBox] = useState<{ w: number; h: number } | null>(null);
  const height = box ? Math.max(0, Math.min(box.h, (box.w * 0.76) / CAR_RATIO, 290)) : 0;
  return (
    <View
      onLayout={(e) => setBox({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}
      style={[{ alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }, style]}
    >
      {height > 40 ? <Car face={face} height={height} tyre={tyre} pulse={pulse} /> : null}
    </View>
  );
}

export function RoundIconButton({ icon, label, onPress, color }: { icon: IconName; label: string; onPress: () => void; color?: string }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      style={({ pressed }) => ({ width: touch.min, height: touch.min, alignItems: 'center', justifyContent: 'center', opacity: pressed ? 0.6 : 1 })}
    >
      <Icon name={icon} size={24} color={color} />
    </Pressable>
  );
}

/** Top panel of a tab: title, one true sentence, and the car. */
export function HeaderPanel({ title, sub, face, children }: { title: string; sub: string; face: Face; children?: ReactNode }) {
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  return (
    <View style={{ backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top + spacing.lg, paddingBottom: spacing.lg, gap: spacing.md, overflow: 'hidden' }}>
      <PanelStatusBar dark={scheme === 'light'} />
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingHorizontal: spacing.gutter }}>
        <View style={{ flex: 1, gap: spacing.xs }}>
          <Text variant="title" accessibilityRole="header">
            {title}
          </Text>
          <Text tone="secondary">{sub}</Text>
        </View>
        <Car face={face} height={84} />
      </View>
      {children}
    </View>
  );
}

/** A small fact on a panel (connected, demo, no GPS). */
export function Chip({ label, dot, icon, bg, fg, onPress }: { label: string; dot?: string; icon?: IconName; bg?: string; fg?: string; onPress?: () => void }) {
  const { colors } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessible={!!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      hitSlop={6}
      style={{
        flexDirection: 'row', alignItems: 'center', gap: spacing.sm, minHeight: 36, paddingHorizontal: 14, paddingVertical: 6,
        borderRadius: radius.md, backgroundColor: bg ?? colors.surfaceRaised, maxWidth: '100%',
      }}
    >
      {dot ? <View style={{ width: 9, height: 9, borderRadius: radius.full, backgroundColor: dot }} /> : null}
      {icon ? <Icon name={icon} size={18} color={fg ?? colors.text} /> : null}
      <Text variant="caption" color={fg} style={{ flexShrink: 1 }}>
        {label}
      </Text>
    </Pressable>
  );
}
