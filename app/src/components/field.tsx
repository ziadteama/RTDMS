import { TextInput, View, type TextInputProps } from 'react-native';

import { radius, spacing, touch, type, useTheme } from '@/theme';

import { Text } from './text';

type FieldProps = TextInputProps & { label: string; error?: string | null };

export function Field({ label, error, style, ...props }: FieldProps) {
  const { colors } = useTheme();
  return <View style={{ gap: spacing.xs }}>
    <Text variant="label">{label}</Text>
    <TextInput placeholderTextColor={colors.textTertiary} {...props}
      accessibilityLabel={label} accessibilityHint={error ?? props.accessibilityHint}
      style={[type.body, { color: colors.text, backgroundColor: colors.surfaceRaised, minHeight: touch.min,
        borderColor: error ? colors.alert.continuous : colors.separator, borderWidth: 1,
        borderRadius: radius.md, paddingHorizontal: spacing.md, paddingVertical: spacing.sm }, style]} />
    {error && <Text variant="caption" accessibilityRole="alert" accessibilityLiveRegion="polite" color={colors.alert.continuous}>{error}</Text>}
  </View>;
}

// Keep leading zeros. Pairing labels can also contain letters.
export function CodeField({ numeric = true, onChangeText, ...props }: FieldProps & { numeric?: boolean }) {
  return <Field autoCapitalize="characters" autoCorrect={false}
    keyboardType={numeric ? 'number-pad' : 'default'} autoComplete={numeric ? 'one-time-code' : 'off'}
    {...props} onChangeText={value => onChangeText?.(numeric ? value.replace(/\D/g, '') : value)} />;
}
