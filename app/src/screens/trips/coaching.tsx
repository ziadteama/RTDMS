/** D6. Weekly coaching, from the last two weeks of this driver's scored drives. */
import { router } from 'expo-router';

import { WeekChart } from '@/components/charts';
import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { RoadScene } from '@/components/illustrations';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useNow } from '@/hooks/use-now';
import { t } from '@/i18n';
import { db, useDbQuery } from '@/state/db';
import { spacing } from '@/theme';
import { moments, weekSay, type Pose } from '@/trips/moments';
import { counts, ROLLING_DAYS, ROLLING_MIN_TRIPS, weeklyTrend } from '@/trips/score';

import { Coach, isAlert, LinkRow, ListCard, Page, tripDates } from './parts';

const ORDER: Pose[] = ['drowsy', 'phone', 'away', 'other'];
const KEY = { drowsy: 'Drowsy', phone: 'Phone', away: 'Away', other: 'Other' } as const;

export default function Coaching() {
  const now = useNow(60_000);
  const trips = useDbQuery(() => db.listTrips());
  const recent = trips.filter((x) => counts(x) && x.endedAt !== null && x.startedAt >= now - ROLLING_DAYS * 86400_000);
  const alertsOf = (id: number, startedAt: number, end: number) =>
    moments(db.events(id).filter((e) => !e.disputed), startedAt, end).filter(isAlert);
  const found = useDbQuery(() => recent.map((x) => alertsOf(x.id, x.startedAt, x.endedAt!)));

  if (recent.length < ROLLING_MIN_TRIPS) {
    return (
      <Page title={t('trips.coaching')}>
        <Scene><RoadScene /></Scene>
        <TitleCard title={t('trips.learning')} copy={t('coach.learningCopy')}>
          <Button title={t('recap.back')} onPress={() => router.dismissTo('/trips')} />
        </TitleCard>
      </Page>
    );
  }
  const last = recent[0]!;
  const worst = (poses: Pose[]) => ORDER.find((p) => poses.includes(p));
  const lastPose = worst(found[0]!.map((m) => m.pose));
  // the most frequent kind over the two weeks is what the tip is about
  const all = found.flat().map((m) => m.pose);
  const top = [...ORDER].sort((a, b) => all.filter((p) => p === b).length - all.filter((p) => p === a).length)[0]!;
  const tip = all.length ? top : 'clean';
  const trend = weeklyTrend(trips, now);
  return (
    <Page title={t('trips.coaching')}>
      <TitleCard title={t(weekSay(trend))} copy={t(lastPose ? `coach.last${KEY[lastPose]}` : 'coach.lastClean')} />
      <Card style={{ paddingHorizontal: 0, gap: spacing.sm }}>
        <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter }}>{t('trips.trend')}</Text>
        <WeekChart weeks={trend} />
      </Card>
      <Coach title={`coach.${tip}`} copy={t(`coach.${tip}Copy`)}>
        <RoadScene />
      </Coach>
      <ListCard>
        <LinkRow icon="trips" label={t('coach.review')} detail={tripDates(last, last.endedAt!)} onPress={() => router.push({ pathname: '/trip/[id]', params: { id: String(last.id) } })} />
      </ListCard>
    </Page>
  );
}
