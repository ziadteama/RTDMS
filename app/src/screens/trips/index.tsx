import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, View } from 'react-native';

import { WeekChart } from '@/components/charts';
import { Row, Section } from '@/components/list';
import { Card, HeaderPanel, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { TripCard } from '@/components/trip-card';
import { useNow } from '@/hooks/use-now';
import { useT } from '@/i18n';
import { parseIncidents } from '@/pi/parse';
import type { PiIncident } from '@/pi/types';
import { pi } from '@/services/pi';
import { db, useDbQuery } from '@/state/db';
import { useLive } from '@/state/live';
import { spacing, TAB_BAR, useTheme } from '@/theme';
import type { Trip } from '@/trips/model';
import { weekSay } from '@/trips/moments';
import { weeklyTrend } from '@/trips/score';
import { formatDateTime } from '@/utils/format';

import { IncidentRows } from '../incident-rows';

function Header({ trips }: { trips: Trip[] }) {
  const t = useT();
  const online = useLive((s) => s.connection === 'online');
  const incidents = useDbQuery(() => db.incidents());
  const [piClips, setPiClips] = useState<PiIncident[] | null>(null);
  useFocusEffect(
    useCallback(() => {
      if (!online) return;
      pi()
        .get('/incidents', 3000)
        .then((v) => setPiClips(parseIncidents(v)))
        .catch(() => setPiClips(null));
    }, [online]),
  );
  const now = useNow(60_000);
  const trend = weeklyTrend(trips, now);
  const linked = new Set(incidents.map((i) => i.piId));
  const piOnly = (piClips ?? []).filter((c) => !linked.has(c.id));
  return (
    <View style={{ gap: spacing.xs, paddingBottom: spacing.xs }}>
      <HeaderPanel title={t('tab.trips')} sub={t(weekSay(trend))} face={online ? 'ok' : 'offline'}>
        <WeekChart weeks={trend} />
      </HeaderPanel>
      <IncidentRows incidents={incidents.slice(0, 5)} dated />
      {piOnly.length ? (
        <Section title={t('incident.piList')}>
          {piOnly.map((c) => (
            <Row
              key={c.id}
              icon="play"
              label={formatDateTime(c.t_crash)}
              detail={`${c.g_peak ? `${c.g_peak.toFixed(1)} g · ` : ''}${c.duration_s} s`}
              chevron
              onPress={() => router.push({ pathname: '/incident/[id]', params: { id: `pi:${c.id}` } })}
            />
          ))}
        </Section>
      ) : null}
    </View>
  );
}

export function Trips() {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  const trips = useDbQuery(() => db.listTrips());
  return (
    <FlatList
      style={{ flex: 1, backgroundColor: colors.background }}
      showsVerticalScrollIndicator={false}
      contentContainerStyle={{ padding: spacing.xs, paddingBottom: insets.bottom + TAB_BAR.space }}
      data={trips}
      keyExtractor={(trip) => String(trip.id)}
      ListHeaderComponent={<Header trips={trips} />}
      ItemSeparatorComponent={() => <View style={{ height: spacing.xs }} />}
      renderItem={({ item }) => <TripCard trip={item} />}
      ListEmptyComponent={
        <Card>
          <Text tone="secondary">{t('trips.empty')}</Text>
        </Card>
      }
    />
  );
}
