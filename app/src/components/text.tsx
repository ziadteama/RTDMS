import { Text as RNText, type TextProps } from 'react-native';

import { type, useTheme, type TypeVariant } from '@/theme';

/** Display sizes are already readable at arm's length; past this, a large system font would push controls off screen. */
const MAX_SCALE: Partial<Record<TypeVariant, number>> = { state: 1.1, countdown: 1.1, figure: 1.2, metric: 1.3, title: 1.4 };

export type Tone = 'primary' | 'secondary' | 'tertiary';

/** The only text primitive: screens never set fontSize or colors directly. */
export function Text({
  variant = 'body',
  tone = 'primary',
  color,
  align,
  style,
  ...props
}: TextProps & { variant?: TypeVariant; tone?: Tone; color?: string; align?: 'auto' | 'center' }) {
  const { colors } = useTheme();
  const toneColor = tone === 'primary' ? colors.text : tone === 'secondary' ? colors.textSecondary : colors.textTertiary;
  return <RNText maxFontSizeMultiplier={MAX_SCALE[variant]} style={[type[variant], { color: color ?? toneColor, textAlign: align }, style]} {...props} />;
}
