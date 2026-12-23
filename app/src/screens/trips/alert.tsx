/** D5. Why this alert, and "it was wrong". Feedback stays on the phone and can be undone. */
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { Car, faceFor } from '@/components/car';
import { Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { PhoneSettings } from '@/components/illustrations';
import { Text } from '@/components/text';
import { t } from '@/i18n';
import { disputeAlert, setPassenger } from '@/services/trips';
import { db } from '@/state/db';
import { rollingScore, SCORE_VERSION } from '@/trips/score';
import { formatTime } from '@/utils/format';

import { LinkRow, ListCard, Page, reasonText, useTrip } from './parts';
import { Sheet } from './sheet';

type Change = 'wrong' | 'undo' | 'passenger' | 'driver';
type Step =
  | { at: 'reason' | 'wrong' | 'passenger' }
  | { at: 'updated'; was: number | null; now: number | null; older: boolean }
  | { at: 'failed'; change: Change };

export default function Alert() {
  const params = useLocalSearchParams<{ trip: string; event: string }>();
  const tripId = Number(params.trip);
  const { trip, alerts, wrong, deductions } = useTrip(tripId);
  const [step, setStep] = useState<Step>({ at: 'reason' });
  // kept here so a failed save never loses it
  const [note, setNote] = useState('');
  const page = (children: React.ReactNode) => <Page title={t('feedback.title')}>{children}</Page>;
  const moment = alerts.find((m) => m.id === Number(params.event));
  if (!trip || !moment) return page(<TitleCard title={t('recap.missing')} />);

  const save = (change: Change) => {
    const passenger = change === 'passenger' || change === 'driver';
    const score = () => (passenger ? rollingScore(db.listTrips(), Date.now()) : (db.getTrip(tripId)?.score ?? null));
    try {
      const was = score();
      if (passenger) setPassenger(tripId, change === 'passenger');
      else disputeAlert(tripId, moment.id, change === 'wrong', change === 'wrong' ? note.trim() || null : null);
      setStep({ at: 'updated', was, now: score(), older: !passenger && trip.scoreVersion !== SCORE_VERSION });
    } catch {
      setStep({ at: 'failed', change });
    }
  };

  if (step.at === 'updated') {
    return page(
      <>
        <Scene><PhoneSettings glyph="check" switches={false} /></Scene>
        <TitleCard title={t('feedback.updated')} copy={t(step.older ? 'feedback.savedOlder' : 'feedback.saved')}>
          {step.now !== null && step.was !== null && !step.older ? (
            <>
              <Text variant="metric">{step.now}</Text>
              <Text tone="secondary">{t('feedback.newScore', { score: step.was })}</Text>
            </>
          ) : null}
          <Button title={t('feedback.toRecap')} onPress={() => router.dismissTo({ pathname: '/trip/[id]', params: { id: params.trip } })} />
        </TitleCard>
      </>,
    );
  }
  if (step.at === 'failed') {
    return page(
      <>
        <Scene><PhoneSettings glyph="failed" switches={false} /></Scene>
        <TitleCard title={t('feedback.failed')} copy={t('feedback.failedCopy')}>
          <Button title={t('feedback.retry')} onPress={() => save(step.change)} />
          <Button title={t('feedback.toAlert')} variant="secondary" onPress={() => setStep({ at: 'reason' })} />
        </TitleCard>
      </>,
    );
  }

  const disputed = wrong.has(moment.id);
  const close = () => setStep({ at: 'reason' });
  return page(
    <>
      <TitleCard
        title={t('moment.at', { what: t(moment.title), time: formatTime(moment.t) })}
        copy={`${reasonText(moment, deductions.find((d) => d.eventId === moment.id))} ${t(`alarm.${moment.pattern}`)}`}
      >
        <Car face={moment.pose === 'other' ? 'ok' : faceFor(moment.pose === 'away' ? 'distracted' : moment.pose, moment.pattern)} height={120} />
      </TitleCard>
      <ListCard title={t('feedback.review')}>
        {disputed ? (
          <LinkRow label={t('feedback.undo')} detail={t('feedback.undoSub')} onPress={() => save('undo')} />
        ) : (
          <LinkRow label={t('feedback.wrong')} detail={t('feedback.wrongSub')} onPress={() => setStep({ at: 'wrong' })} />
        )}
        {trip.role === 'passenger' ? (
          <LinkRow label={t('recap.driving')} detail={t('recap.drivingSub')} onPress={() => save('driver')} />
        ) : (
          <LinkRow label={t('feedback.passenger')} detail={t('feedback.passengerSub')} onPress={() => setStep({ at: 'passenger' })} />
        )}
      </ListCard>
      {step.at === 'wrong' ? (
        <Sheet onClose={close}>
          <TitleCard title={t('feedback.wrongTitle')} copy={t('feedback.wrongCopy')}>
            <Field label={t('feedback.note')} placeholder={t('feedback.notePlaceholder')} value={note} onChangeText={setNote} multiline />
            <Button title={t('feedback.save')} onPress={() => save('wrong')} />
            <Button title={t('common.cancel')} variant="ghost" onPress={close} />
          </TitleCard>
        </Sheet>
      ) : null}
      {step.at === 'passenger' ? (
        <Sheet onClose={close}>
          <TitleCard title={t('feedback.passengerTitle')} copy={t('feedback.passengerCopy')}>
            <Button title={t('feedback.mark')} onPress={() => save('passenger')} />
            <Button title={t('common.cancel')} variant="ghost" onPress={close} />
          </TitleCard>
        </Sheet>
      ) : null}
    </>,
  );
}
