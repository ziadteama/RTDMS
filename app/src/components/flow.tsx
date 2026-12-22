import type { ReactNode } from 'react';
import { ScrollView, View } from 'react-native';

import { t } from '@/i18n';
import { palettes, radius, spacing, touch, useTheme } from '@/theme';

import { Card, RoundIconButton, useInsets } from './panel';
import { Text } from './text';

type FlowProps = {
  title: string;
  onBack?: () => void;
  progress?: { step: number; total: number };
  children: ReactNode;
  actions?: ReactNode;
};

export function GuidedPage({ title, onBack, progress, children, actions }: FlowProps) {
  const { colors } = useTheme();
  const insets = useInsets();
  return (
    <View style={{ flex: 1, paddingTop: insets.top, paddingBottom: insets.bottom, backgroundColor: colors.background }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: touch.min, paddingLeft: onBack ? spacing.xs : spacing.md, paddingRight: spacing.md }}>
        {onBack && <RoundIconButton icon="back" label={t('common.back')} onPress={onBack} color={colors.onInk} />}
        <Text variant="headline" accessibilityRole="header" color={colors.onInk} style={{ flex: 1 }}>{title}</Text>
        {progress && <Text variant="caption" color={colors.onInkMuted} accessibilityLabel={t('flow.step', progress)}>
          {t('flow.count', progress)}
        </Text>}
      </View>
      {progress && <View style={{ flexDirection: 'row', gap: spacing.xs, paddingHorizontal: spacing.lg, paddingBottom: spacing.md }}>
        {Array.from({ length: progress.total }, (_, i) =>
          <View key={i} style={{ flex: 1, height: spacing.xs, borderRadius: radius.full,
            backgroundColor: i < progress.step ? colors.car.light : palettes.dark.car.tyre }} />)}
      </View>}
      <ScrollView keyboardShouldPersistTaps="handled" style={{ flex: 1 }}
        contentContainerStyle={{ flexGrow: 1, gap: spacing.xs, padding: spacing.xs }}>
        {children}
      </ScrollView>
      {actions && <ScrollView keyboardShouldPersistTaps="handled" style={{ flexGrow: 0, maxHeight: '45%' }}>
        <Card style={{ marginHorizontal: spacing.xs, marginBottom: spacing.xs, paddingVertical: spacing.lg, gap: spacing.sm }}>{actions}</Card>
      </ScrollView>}
    </View>
  );
}

export function Scene({ children, caption }: { children: ReactNode; caption?: string }) {
  return <Card style={{ flexGrow: 1, alignItems: 'center', justifyContent: 'center', paddingVertical: spacing.md }}>
    {children}
    {caption && <Text variant="caption" tone="secondary" align="center">{caption}</Text>}
  </Card>;
}

export function TitleCard({ title, copy, children }: { title: string; copy?: string; children?: ReactNode }) {
  return <Card>
    <View style={{ gap: spacing.xs }}>
      <Text variant="title" accessibilityRole="header">{title}</Text>
      {copy && <Text tone="secondary">{copy}</Text>}
    </View>
    {children}
  </Card>;
}
