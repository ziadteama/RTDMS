import { t } from '@/i18n';
import { Children, Fragment, type ReactNode } from 'react';
import { Pressable, StyleSheet, View, type AccessibilityProps } from 'react-native';

import { radius, spacing, touch, useTheme } from '@/theme';

import { Icon, type IconName } from './icon';
import { Text } from './text';

/**
 * Grouped list: one card per group with its title inside, hairline separators, no card per row.
 * Rows highlight their background on press (they never scale).
 */
export function Section({ title, footer, children }: { title?: string; footer?: string; children: ReactNode }) {
  const { colors } = useTheme();
  const rows = Children.toArray(children).filter(Boolean);
  return (
    <View style={{ backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', overflow: 'hidden', paddingVertical: spacing.sm }}>
      {title ? (
        <Text variant="caption" tone="secondary" style={{ paddingHorizontal: spacing.gutter, paddingTop: spacing.md, paddingBottom: spacing.xs }} accessibilityRole="header">
          {title}
        </Text>
      ) : null}
      {rows.map((row, i) => (
        <Fragment key={i}>
          {i > 0 ? <View style={{ height: StyleSheet.hairlineWidth, backgroundColor: colors.separator, marginHorizontal: spacing.gutter }} /> : null}
          {row}
        </Fragment>
      ))}
      {footer ? (
        <Text variant="caption" tone="secondary" style={{ paddingHorizontal: spacing.gutter, paddingTop: spacing.xs, paddingBottom: spacing.md }}>
          {footer}
        </Text>
      ) : null}
    </View>
  );
}

export function Row({
  label,
  detail,
  value,
  icon,
  iconColor,
  onPress,
  chevron,
  destructive,
  disabled,
  right,
  valueColor,
  accessibilityRole = 'button',
  accessibilityState,
}: {
  label: string;
  detail?: string;
  value?: string;
  icon?: IconName;
  iconColor?: string;
  onPress?: () => void;
  chevron?: boolean;
  destructive?: boolean;
  disabled?: boolean;
  right?: ReactNode;
  valueColor?: string;
  accessibilityRole?: AccessibilityProps['accessibilityRole'];
  accessibilityState?: AccessibilityProps['accessibilityState'];
}) {
  const { colors } = useTheme();
  const labelColor = destructive ? colors.alert.continuous : colors.text;
  const body = (pressed: boolean) => (
    <View
      style={{
        minHeight: touch.min,
        paddingHorizontal: spacing.gutter,
        paddingVertical: spacing.sm,
        flexDirection: 'row',
        alignItems: 'center',
        gap: spacing.md,
        backgroundColor: pressed ? colors.surfaceRaised : 'transparent',
        opacity: disabled ? 0.45 : 1,
      }}
    >
      {icon ? <Icon name={icon} size={21} color={iconColor ?? (destructive ? colors.alert.continuous : colors.textSecondary)} /> : null}
      <View style={{ flex: 1, minWidth: '40%', gap: spacing.xxs }}>
        <Text variant={detail ? 'label' : 'body'} color={labelColor}>
          {label}
        </Text>
        {detail ? (
          <Text variant="caption" tone="secondary">
            {detail}
          </Text>
        ) : null}
      </View>
      {value !== undefined ? (
        <Text variant="body" tone="secondary" color={valueColor} selectable style={{ maxWidth: '48%', fontVariant: ['tabular-nums'] }}>
          {value}
        </Text>
      ) : null}
      {right != null ? <View style={{ flexShrink: 0, maxWidth: '55%' }}>{right}</View> : null}
      {chevron ? <Icon name="chevron" size={16} color={colors.textTertiary} /> : null}
    </View>
  );
  if (!onPress) return body(false);
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled}
      accessibilityRole={accessibilityRole}
      accessibilityLabel={label}
      accessibilityHint={detail}
      accessibilityValue={value ? { text: value } : undefined}
      accessibilityState={disabled !== undefined ? { disabled, ...accessibilityState } : accessibilityState}
    >
      {({ pressed }) => body(pressed)}
    </Pressable>
  );
}

export function KeyValue({ label, value }: { label: string; value: string | null }) {
  return <Row label={label} value={value ?? t('common.unavailable')} />;
}
