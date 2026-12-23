import { View } from 'react-native';

import { t } from '@/i18n';
import { spacing, useTheme } from '@/theme';

import { StatusIcon } from './illustrations';
import { Text } from './text';

const glyph = {
  QUEUED: 'clock', SUBMITTING: 'clock', WAITING: 'clock', SENT: 'sent', DELIVERED: 'delivered',
  UNKNOWN: 'unknown', FAILED: 'failed', NOT_NEEDED: 'minus', NOT_ENROLLED: 'minus', OPTED_OUT: 'minus',
} as const;

export type Delivery = { channel: 'phone' | 'cloud' | 'push'; state: keyof typeof glyph | null };

// Pass the observed channel result. A composer opening or a missing callback is UNKNOWN.
export function DeliveryRow({ name, phone, channels }: { name: string; phone?: string; channels: Delivery[] }) {
  const { colors } = useTheme();
  return <View style={{ gap: spacing.sm, paddingVertical: spacing.md }}>
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', flexWrap: 'wrap',
      borderBottomWidth: 1, borderColor: colors.separator, paddingBottom: spacing.sm }}>
      <Text variant="headline">{name}</Text>
      {phone && <Text variant="caption" tone="secondary">{phone}</Text>}
    </View>
    {channels.map(({ channel, state }) => {
      const status = state && Object.hasOwn(glyph, state) ? state : 'UNKNOWN';
      const color = status === 'FAILED' ? colors.alert.continuous : colors.text;
      return <View key={channel} accessible accessibilityLiveRegion="polite"
        style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', minHeight: 28 }}>
        <Text tone="secondary">{t(`delivery.${channel}`)}</Text>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.xs, maxWidth: '100%' }}>
          <StatusIcon glyph={glyph[status]} color={color} />
          <Text variant="label" color={color} style={{ flexShrink: 1 }}>{t(`delivery.${status}`)}</Text>
        </View>
      </View>;
    })}
  </View>;
}
