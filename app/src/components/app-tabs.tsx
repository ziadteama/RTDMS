import { usePathname } from 'expo-router';
import { TabList, TabSlot, TabTrigger, Tabs, type TabTriggerSlotProps } from 'expo-router/ui';
import { Pressable, View } from 'react-native';
import Animated, { cubicBezier, useReducedMotion } from 'react-native-reanimated';
import { create } from 'zustand';

import { useT } from '@/i18n';
import { motion, TAB_BAR, useTheme } from '@/theme';

import { Icon, type IconName } from './icon';
import { useInsets } from './panel';
import { Text } from './text';

/** The Drive screen hides the bar while the driving lock is on; every other screen keeps it. */
export const useTabBar = create<{ hidden: boolean }>(() => ({ hidden: false }));

const TABS = ['live', 'trips', 'settings'] as const;

function TabButton({ on, icon, label, onPress, onLongPress }: TabTriggerSlotProps & { on: boolean; icon: IconName; label: string }) {
  const { colors } = useTheme();
  const color = on ? colors.onInk : colors.onInkMuted;
  return (
    <Pressable
      onPress={onPress}
      onLongPress={onLongPress}
      accessibilityRole="tab"
      accessibilityLabel={label}
      accessibilityState={{ selected: on }}
      style={{ flex: 1, alignItems: 'center', justifyContent: 'center', gap: 2, paddingBottom: 4 }}
    >
      <Icon name={icon} size={25} color={color} />
      <Text variant="caption" color={color} maxFontSizeMultiplier={1.2} numberOfLines={1}>
        {label}
      </Text>
    </Pressable>
  );
}

/** Floating tab bar on ink. The yellow bar slides to the open tab; the screens themselves switch at once. */
export function AppTabs() {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  const reduced = useReducedMotion();
  const hidden = useTabBar((s) => s.hidden);
  const path = usePathname();
  const active = Math.max(0, TABS.findIndex((name) => path.startsWith(`/${name}`)));
  const ease = { transitionDuration: reduced ? 0 : motion.base, transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1) };
  return (
    <Tabs style={{ flex: 1, backgroundColor: colors.background }}>
      <TabSlot style={{ flex: 1 }} />
      {/* the router reads the tabs from a TabList placed directly in Tabs, so the list is the bar itself */}
      <TabList asChild>
        <Animated.View
          pointerEvents={hidden ? 'none' : 'box-none'}
          accessibilityElementsHidden={hidden}
          importantForAccessibility={hidden ? 'no-hide-descendants' : 'auto'}
          aria-hidden={hidden}
          style={{
            position: 'absolute', start: TAB_BAR.margin, end: TAB_BAR.margin, bottom: insets.bottom + TAB_BAR.margin, height: TAB_BAR.height, flexDirection: 'row',
            borderRadius: 26, borderCurve: 'continuous', borderWidth: 1, borderColor: 'rgba(255,255,255,0.14)', backgroundColor: colors.background,
            transform: [{ translateY: hidden ? TAB_BAR.space + insets.bottom + TAB_BAR.margin : 0 }],
            transitionProperty: 'transform',
            ...ease,
          }}
        >
          <TabTrigger name="live" href="/live" asChild>
            <TabButton on={active === 0} icon="live" label={t('tab.live')} />
          </TabTrigger>
          <TabTrigger name="trips" href="/trips" asChild>
            <TabButton on={active === 1} icon="trips" label={t('tab.trips')} />
          </TabTrigger>
          <TabTrigger name="settings" href="/settings" asChild>
            <TabButton on={active === 2} icon="settings" label={t('tab.settings')} />
          </TabTrigger>
          <Animated.View
            pointerEvents="none"
            style={{ position: 'absolute', bottom: 5, start: 0, width: '33.333%', alignItems: 'center', transform: [{ translateX: `${active * 100}%` }], transitionProperty: 'transform', ...ease }}
          >
            <View style={{ width: 26, height: 3, borderRadius: 2, backgroundColor: colors.panel.short_beep.bg }} />
          </Animated.View>
        </Animated.View>
      </TabList>
    </Tabs>
  );
}
