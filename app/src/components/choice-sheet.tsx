import type { ReactNode } from 'react';
import { t } from '@/i18n';
import { Button } from './button';
import { useInsets } from './panel';
import { Modal, Pressable, ScrollView, StyleSheet, View } from 'react-native';

import { radius, spacing, useTheme } from '@/theme';

import { Icon } from './icon';
import { Row, Section } from './list';
import { Text } from './text';

function Sheet({ label, onClose, children, testID, closeLabel }: {
  label: string; onClose: () => void; children: ReactNode; testID: string; closeLabel: string;
}) {
  const { colors } = useTheme();
  const insets = useInsets();
  return (
    <Modal testID={testID} visible transparent animationType="none" statusBarTranslucent onRequestClose={onClose}>
      <View style={{ flex: 1, justifyContent: 'flex-end' }} accessibilityViewIsModal>
        <Pressable accessibilityRole="button" accessibilityLabel={closeLabel} onPress={onClose}
          style={[StyleSheet.absoluteFill, { backgroundColor: colors.scrim }]} />
        <View style={{
          maxHeight: '80%', backgroundColor: colors.surface,
          borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg,
          paddingTop: spacing.xl, paddingBottom: Math.max(insets.bottom, spacing.lg), gap: spacing.md,
        }}>
          <ScrollView keyboardShouldPersistTaps="handled">
            <View style={{ alignSelf: 'center', width: 36, height: spacing.xs, borderRadius: radius.full, backgroundColor: colors.textTertiary, marginBottom: spacing.md }} />
            <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter }}>{label}</Text>
            {children}
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

export function ConfirmSheet({ title, copy, confirm, cancel = t('common.cancel'), destructive, onConfirm, onCancel }: {
  title: string; copy: string; confirm: string; cancel?: string; destructive?: boolean;
  onConfirm: () => void; onCancel: () => void;
}) {
  return <Sheet label={title} onClose={onCancel} closeLabel={t('common.dismiss')} testID="confirm-sheet">
    <View style={{ paddingHorizontal: spacing.gutter, paddingTop: spacing.xs, gap: spacing.sm }}>
      <Text tone="secondary" style={{ marginBottom: spacing.lg }}>{copy}</Text>
      <Button title={confirm} variant={destructive ? 'destructive' : 'primary'} onPress={onConfirm} />
      <Button title={cancel} variant="ghost" onPress={onCancel} />
    </View>
  </Sheet>;
}

export function ChoiceSheet<T extends string>({ label, value, options, onChange, onClose }: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  onClose: () => void;
}) {
  const { colors } = useTheme();
  return <Sheet label={label} onClose={onClose} closeLabel={t('common.closeOptions')} testID="choice-sheet">
    <Section>
      {options.map((option) => (
        <Row key={option.value} label={option.label} accessibilityRole="radio"
          accessibilityState={{ checked: option.value === value }}
          onPress={() => { onChange(option.value); onClose(); }}
          right={option.value === value ? <Icon name="check" color={colors.textSecondary} /> : undefined} />
      ))}
    </Section>
  </Sheet>;
}
