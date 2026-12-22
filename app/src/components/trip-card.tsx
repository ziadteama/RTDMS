import { router } from 'expo-router';
import { useRef, type ComponentRef } from 'react';
import { Pressable, View } from 'react-native';

import { useNow } from '@/hooks/use-now';
import { useT } from '@/i18n';
import { db, useDbQuery } from '@/state/db';
import { radius, spacing, useTheme } from '@/theme';
import type { Trip } from '@/trips/model';
import { moments, tripSay } from '@/trips/moments';
import { formatDateTime, formatDuration } from '@/utils/format';

import { DrivePath } from './drive-path';
import { Text } from './text';

/** One drive: what happened in a sentence, the score, and the path. Opens the trip from where it stands. */
export function TripCard({ trip }: { trip: Trip }) {
  const t = useT();
  const { colors } = useTheme();
  const now = useNow(60_000);
  const events = useDbQuery(() => db.events(trip.id));
  const pathRef = useRef<ComponentRef<typeof View>>(null);
  const ms = moments(events, trip.startedAt, trip.endedAt ?? now);
  const say = tripSay(trip, ms, events.some((e) => e.kind === 'disconnected'));
  const title = t(say.key, { n: say.n ?? 0 });
  const units = { h: t('common.h'), min: t('common.min'), s: t('live.s') };
  const a = trip.summary.alerts;
  const count = a.short_beep + a.repeated + a.continuous + a.max;
  const meta = [
    formatDateTime(trip.startedAt),
    formatDuration((trip.endedAt ?? now) - trip.startedAt, units),
    count === 1 ? t('trips.alertsOne') : t('trips.alerts', { n: count }),
    ...(trip.demo ? [t('trips.demo')] : []),
  ].join(', ');

  const open = () => {
    const go = (from?: number) => router.push({ pathname: '/trip/[id]', params: { id: String(trip.id), ...(from === undefined ? {} : { from: String(Math.round(from)) }) } });
    if (pathRef.current) pathRef.current.measureInWindow((_x, y) => go(y));
    else go();
  };

  return (
    <Pressable
      onPress={open}
      accessibilityRole="button"
      accessibilityLabel={`${title}. ${meta}. ${t('trips.score')} ${trip.score ?? '—'}`}
      style={({ pressed }) => ({ backgroundColor: pressed ? colors.surfaceRaised : colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: spacing.gutter, paddingBottom: spacing.md, overflow: 'hidden' })}
    >
      <View style={{ flexDirection: 'row', gap: spacing.lg, paddingHorizontal: spacing.gutter }}>
        <View style={{ flex: 1, gap: spacing.xs }}>
          <Text variant="headline">{title}</Text>
          <Text variant="caption" tone="secondary">
            {meta}
          </Text>
        </View>
        <View style={{ alignItems: 'flex-end' }}>
          <Text variant="metric">{trip.score ?? '—'}</Text>
          <Text variant="caption" tone="secondary">
            {t('trips.score').toLowerCase()}
          </Text>
        </View>
      </View>
      <View ref={pathRef} collapsable={false}>
        <DrivePath moments={ms} seed={trip.id} />
      </View>
    </Pressable>
  );
}
