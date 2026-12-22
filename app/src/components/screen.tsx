import type { ReactNode } from 'react';
import { ScrollView, type ScrollViewProps } from 'react-native';

import { spacing, useTheme } from '@/theme';

import { useInsets } from './panel';

/** Scrollable stack of cards on the ink, with a thin gap between them. Everything in it sits in a card. */
export function Screen({ children, style, contentContainerStyle, ...props }: ScrollViewProps & { children: ReactNode }) {
  const { colors } = useTheme();
  const insets = useInsets();
  return (
    <ScrollView
      contentInsetAdjustmentBehavior="automatic"
      keyboardShouldPersistTaps="handled"
      showsVerticalScrollIndicator={false}
      style={[{ flex: 1, backgroundColor: colors.background }, style]}
      contentContainerStyle={[{ padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + spacing.xl }, contentContainerStyle]}
      {...props}
    >
      {children}
    </ScrollView>
  );
}
