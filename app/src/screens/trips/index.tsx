/** D1. Trips list: rolling score, weekly trend, the drives. */
import { router, useFocusEffect } from 'expo-router';
import { memo, useCallback, useMemo } from 'react';
import { FlatList, Pressable, View } from 'react-native';

import { WeekChart } from '@/components/charts';
import { TitleCard } from '@/components/flow';
import { Icon } from '@/components/icon';
import { RoadScene } from '@/components/illustrations';
import { Card, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { useNow } from '@/hooks/use-now';
import { t } from '@/i18n';
import { applyRetention } from '@/services/trips-data';
import { db, useDbQuery } from '@/state/db';
import type { StoredTrip } from '@/state/db-api';
import { radius, spacing, TAB_BAR, touch, useTheme } from '@/theme';
import { gapsOf, moments, tripSay, weekSay } from '@/trips/moments';
import { rollingScore, weeklyTrend } from '@/trips/score';
import { formatDateTime } from '@/utils/format';

import { alertCount, duration, isAlert, LinkRow, ListCard, ListPage, Summary } from './parts';

export const TripRow = memo(function TripRow({ trip }: { trip: StoredTrip }) {
  const { colors } = useTheme();
  const events = useDbQuery(() => db.events(trip.id));
  const monitoring = useDbQuery(() => db.monitoring(trip.id));
  const end = trip.endedAt ?? trip.startedAt + trip.summary.onlineS * 1000;
  const ms = moments(events.filter((e) => !e.disputed), trip.startedAt, end);
  const say = tripSay(trip, ms, gapsOf(events, monitoring).length > 0);
  const title = t(say.key, { n: say.n ?? 0 });
  const meta = [
    formatDateTime(trip.startedAt),
    duration(end - trip.startedAt),
    alertCount(ms.filter(isAlert).length),
    ...(trip.role === 'passenger' ? [t('trips.passenger')] : []),
    ...(trip.demo ? [t('trips.demo')] : []),
  ].join(' · ');
  const score = trip.role === 'passenger' ? null : trip.score;
  return (
    <Pressable
      onPress={(e) => router.push({ pathname: '/trip/[id]', params: { id: String(trip.id), from: String(Math.round(e?.nativeEvent?.pageY ?? 0)) } })}
      accessibilityRole="button"
      accessibilityLabel={`${title}. ${meta}. ${t('trips.score')} ${score ?? t('score.unavailable')}`}
      style={({ pressed }) => ({
        flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: touch.large, paddingHorizontal: spacing.gutter, paddingVertical: spacing.md,
        borderRadius: radius.lg, backgroundColor: pressed ? colors.surfaceRaised : colors.surface,
      })}
    >
      <View style={{ flex: 1, gap: spacing.xs }}>
        <Text variant="label">{title}</Text>
        <Text variant="caption" tone="secondary">{meta}</Text>
      </View>
      <Text variant="metricSmall">{score ?? t('common.unknown')}</Text>
      <Icon name="chevron" size={16} color={colors.textTertiary} />
    </Pressable>
  );
});

function Header({ trips }: { trips: StoredTrip[] }) {
  const now = useNow(60_000);
  const trend = useMemo(() => weeklyTrend(trips, now), [trips, now]);
  const rolling = rollingScore(trips, now);
  if (!trips.length) return null;
  return (
    <View style={{ gap: spacing.xs, paddingBottom: spacing.xs }}>
      <Summary
        title={t(rolling === null ? 'trips.learning' : weekSay(trend))}
        detail={t(rolling === null ? 'trips.rollingFew' : 'trips.rolling')}
        score={rolling}
      >
        {trend.some((w) => w.score !== null) ? (
          <View style={{ gap: spacing.sm }}>
            <Text variant="label" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter }}>{t('trips.trend')}</Text>
            <WeekChart weeks={trend} />
          </View>
        ) : null}
      </Summary>
      <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter, paddingTop: spacing.sm }}>{t('trips.recent')}</Text>
    </View>
  );
}

/** Crashes and SOS that belong to no saved drive: still reachable. */
function Loose() {
  const loose = useDbQuery(() => db.incidents().filter((i) => i.tripId === null));
  if (!loose.length) return null;
  return (
    <View style={{ paddingTop: spacing.xs }}>
      <ListCard title={t('trips.loose')}>
        {loose.map((i) => (
          <LinkRow key={i.id} icon="sos" label={t(`trips.loose.${i.kind}`)} detail={formatDateTime(i.t)}
            onPress={() => router.push({ pathname: '/incident/[id]', params: { id: String(i.id) } })} />
        ))}
      </ListCard>
    </View>
  );
}

export function Trips() {
  const insets = useInsets();
  const trips = useDbQuery(() => db.listTrips());
  useFocusEffect(useCallback(() => applyRetention(), []));
  return (
    <ListPage title={t('tab.trips')}>
      <FlatList
        showsVerticalScrollIndicator={false}
        contentContainerStyle={{ flexGrow: 1, padding: spacing.xs, paddingBottom: insets.bottom + TAB_BAR.space }}
        data={trips}
        keyExtractor={(trip) => String(trip.id)}
        ListHeaderComponent={<Header trips={trips} />}
        ItemSeparatorComponent={() => <View style={{ height: spacing.xs }} />}
        renderItem={({ item }) => <TripRow trip={item} />}
        ListEmptyComponent={
          <TitleCard title={t('trips.emptyTitle')} copy={t('trips.emptyCopy')}>
            <RoadScene />
          </TitleCard>
        }
        ListFooterComponent={
          <>
          <Loose />
          {trips.length ? (
            <View style={{ paddingTop: spacing.xs }}>
              <ListCard>
                <LinkRow icon="trips" label={t('trips.coaching')} detail={t('trips.coachingSub')} onPress={() => router.push('/trips/coaching')} />
                <LinkRow icon="play" label={t('trips.clips')} onPress={() => router.push('/trips/clips')} />
              </ListCard>
            </View>
          ) : (
            <Card style={{ marginTop: spacing.xs, paddingHorizontal: spacing.md }}>
              <LinkRow icon="play" label={t('trips.clips')} onPress={() => router.push('/trips/clips')} />
            </Card>
          )}
          </>
        }
      />
    </ListPage>
  );
}
