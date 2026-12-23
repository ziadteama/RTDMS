/** D4. Why this score. */
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { TitleCard } from '@/components/flow';
import { Card } from '@/components/panel';
import { t } from '@/i18n';
import { spacing } from '@/theme';
import { SCORE_VERSION } from '@/trips/score';
import { formatTime } from '@/utils/format';

import { EventRow, ListCard, Page, reasonText, Summary, TripPath, useTrip } from './parts';

export default function Score() {
  const { trip: id } = useLocalSearchParams<{ trip: string }>();
  const { trip, end, moments, alerts, gaps, wrong, deductions } = useTrip(Number(id));
  const [open, setOpen] = useState<number | null>(null);
  const page = (children: React.ReactNode) => <Page title={t('recap.why')}>{children}</Page>;
  if (!trip) return page(<TitleCard title={t('recap.missing')} />);
  if (trip.score === null || trip.role === 'passenger') {
    return page(<TitleCard title={t('evidence.unscored')} copy={t(trip.role === 'passenger' ? 'feedback.passengerCopy' : 'recap.shortCopy')} />);
  }
  if (trip.scoreVersion !== SCORE_VERSION) {
    return page(
      <Summary title={t('evidence.older')} detail={t('evidence.olderCopy')} score={trip.score}>
        <TripPath moments={moments} gaps={gaps} startedAt={trip.startedAt} end={end} seed={trip.id} />
      </Summary>,
    );
  }
  const counted = deductions.filter((d) => !wrong.has(d.eventId)).length;
  const title = counted === 0 ? t('evidence.none') : counted === 1 ? t('evidence.one') : counted === 2 ? t('evidence.two') : t('evidence.many', { n: counted });
  const chosen = alerts.find((m) => m.id === open);
  return page(
    <>
      <Summary title={title} detail={t('evidence.start')} score={trip.score}>
        <TripPath moments={moments} gaps={gaps} startedAt={trip.startedAt} end={end} seed={trip.id} />
      </Summary>
      {deductions.length ? (
        <ListCard title={t('evidence.points')}>
          {deductions.map((d) => {
            const m = alerts.find((a) => a.id === d.eventId);
            return m ? (
              <EventRow
                key={d.eventId}
                moment={m}
                selected={open === d.eventId}
                detail={wrong.has(d.eventId) ? t('recap.wrong') : reasonText(m, d)}
                points={wrong.has(d.eventId) ? 0 : d.points}
                onPress={() => setOpen(d.eventId)}
              />
            ) : null;
          })}
        </ListCard>
      ) : null}
      {chosen ? (
        <Card style={{ gap: spacing.sm }}>
          <TitleCard
            title={t('moment.at', { what: t(chosen.title), time: formatTime(chosen.t) })}
            copy={`${reasonText(chosen, deductions.find((d) => d.eventId === chosen.id))} ${t(`alarm.${chosen.pattern}`)}`}
          />
          <Button title={t('evidence.review')} onPress={() => router.push({ pathname: '/trips/alert', params: { trip: id, event: String(chosen.id) } })} />
          <Button title={t('evidence.close')} variant="ghost" onPress={() => setOpen(null)} />
        </Card>
      ) : deductions.length ? (
        <TitleCard title={t('score.outOf', { score: trip.score })} copy={t('evidence.choose')} />
      ) : null}
    </>,
  );
}
