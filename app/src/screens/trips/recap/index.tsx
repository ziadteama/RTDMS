/** D2. Trip recap. */
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { useWindowDimensions } from 'react-native';
import Animated, { useAnimatedStyle, useReducedMotion, useSharedValue, withSpring } from 'react-native-reanimated';

import { Button } from '@/components/button';
import { Car } from '@/components/car';
import { ConfirmSheet } from '@/components/choice-sheet';
import { ContentState } from '@/components/content-state';
import { Scene, TitleCard } from '@/components/flow';
import { PhoneSettings, RoadScene } from '@/components/illustrations';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { t } from '@/i18n';
import { syncClips, usePollPending } from '@/services/clips';
import { currentTripId, finalizeTrip, setPassenger } from '@/services/trips';
import { deleteTrip } from '@/services/trips-data';
import { db, useDbQuery } from '@/state/db';
import { useLive } from '@/state/live';
import { motion, spacing } from '@/theme';
import { tripSay, type Moment } from '@/trips/moments';
import { MIN_WATCHED_S } from '@/trips/score';
import { formatTime } from '@/utils/format';

import { alertCount, Coach, duration, EventRow, LinkRow, ListCard, Page, Summary, tripDates, TripPath, useTrip } from '../parts';

/** The overview card slides from where the drive was tapped; a plain appearance under reduce motion. */
function useOpening(from: number | null) {
  const { height } = useWindowDimensions();
  const reduced = useReducedMotion();
  const p = useSharedValue(from === null || reduced ? 1 : 0);
  useEffect(() => {
    p.set(withSpring(1, motion.openSpring));
  }, [p]);
  const start = from === null ? 0 : Math.min(from, height) - height * 0.15;
  return useAnimatedStyle(() => ({ transform: [{ translateY: (1 - p.get()) * start }] }));
}

/** The last card of a finished drive: heart rate when there is any, and removing the drive. */
function DriveFooter({ tripId }: { tripId: number }) {
  const [ask, setAsk] = useState(false);
  const [kept, setKept] = useState(false);
  const heart = useDbQuery(() => {
    const bpm = db.hr(tripId).map((p) => p.bpm);
    return bpm.length
      ? { avg: Math.round(bpm.reduce((a, b) => a + b, 0) / bpm.length), lo: Math.round(Math.min(...bpm)), hi: Math.round(Math.max(...bpm)) }
      : null;
  });
  return (
    <>
      <ListCard>
        {heart ? <LinkRow icon="heart" label={t('recap.heart', heart)} detail={t('recap.heartNote')} /> : null}
        <LinkRow icon="delete" label={t('recap.delete')} onPress={() => { setKept(false); setAsk(true); }} />
        {kept ? <Text accessibilityRole="alert">{t('recap.deleteKept')}</Text> : null}
      </ListCard>
      {ask ? (
        <ConfirmSheet title={t('recap.deleteTitle')} copy={t('recap.deleteCopy')} confirm={t('recap.delete')} destructive
          onCancel={() => setAsk(false)}
          onConfirm={() => {
            setAsk(false);
            // Refused while an SOS still needs this drive.
            if (deleteTrip(tripId)) router.dismissTo('/trips');
            else setKept(true);
          }} />
      ) : null}
    </>
  );
}

export function TripDetail() {
  const { id, from } = useLocalSearchParams<{ id: string; from?: string }>();
  const { trip, end, moments, alerts, emergencies, gaps, wrong } = useTrip(Number(id));
  const online = useLive((s) => s.connection === 'online');
  const opening = useOpening(from === undefined ? null : Number(from));
  const [retryFailed, setRetryFailed] = useState(false);
  const incidents = useDbQuery(() => db.incidents(Number(id)));
  const clips = useDbQuery(() => db.clips());
  const linked = incidents.map((i) => clips.find((c) => c.incidentId === i.piId));
  const hasUnitClip = incidents.some((i) => i.piId !== null);
  useEffect(() => {
    if (hasUnitClip) void syncClips();
  }, [hasUnitClip]);
  usePollPending(linked);
  /** What the unit says about the video of the incident behind a moment. */
  const videoOf = (m: Moment) => {
    const incident = incidents.find((i) => i.piId !== null && Math.abs(i.t - m.t) <= 60_000);
    const clip = clips.find((c) => c.incidentId === incident?.piId);
    return clip ? clip.state : null;
  };
  const emergencyDetail = (m: Moment) => {
    const seen = t(m.title === 'moment.crash' ? 'recap.crashSeen' : m.title === 'moment.sos' ? 'recap.sosSeen' : 'recap.unresponsiveSeen');
    const video = videoOf(m);
    return video ? t('recap.clip', { seen, video: t(`clips.at.${video}`) }) : seen;
  };
  const toTrips = <Button title={t('recap.back')} onPress={() => router.dismissTo('/trips')} />;
  const page = (children: React.ReactNode) => <Page title={t('recap.title')}>{children}</Page>;

  if (!trip) return page(<TitleCard title={t('recap.missing')}>{toTrips}</TitleCard>);

  if (trip.endedAt === null) {
    const current = currentTripId() === trip.id;
    if (current && online) {
      return page(
        <>
          <Scene><RoadScene face="drive" /></Scene>
          <TitleCard title={t('recap.running')} copy={t('recap.runningCopy')}>{toTrips}</TitleCard>
        </>,
      );
    }
    if (current) {
      return page(
        <>
          <Scene><PhoneSettings glyph="path" switches={false} /></Scene>
          <ContentState state="loading" title={t('recap.preparing')} copy={t('recap.preparingCopy')} />
        </>,
      );
    }
    return page(
      <>
        <Scene><PhoneSettings glyph="failed" switches={false} /></Scene>
        <TitleCard title={t('recap.failed')} copy={t('recap.failedCopy')}>
          <Button
            title={t('common.retry')}
            onPress={() => {
              try {
                finalizeTrip(trip.id);
                setRetryFailed(false);
              } catch {
                setRetryFailed(true);
              }
            }}
          />
          {retryFailed ? <ContentState state="error" title={t('feedback.failed')} /> : null}
          <Button title={t('recap.back')} variant="secondary" onPress={() => router.dismissTo('/trips')} />
        </TitleCard>
      </>,
    );
  }

  const passenger = trip.role === 'passenger';
  const counted = alerts.filter((m) => !wrong.has(m.id));
  const say = tripSay(trip, [...counted, ...emergencies].sort((a, b) => a.t - b.t), gaps.length > 0);
  const unscored = trip.score === null;
  const short = unscored && (end - trip.startedAt) / 1000 < MIN_WATCHED_S;
  const params = { trip: String(trip.id) };
  const replay = (at?: number) => router.push({ pathname: '/trips/replay', params: at === undefined ? params : { ...params, at: String(at) } });
  const review = (m: Moment) => router.push({ pathname: '/trips/alert', params: { ...params, event: String(m.id) } });

  if (short && !moments.length && !gaps.length) {
    return page(
      <>
        <Scene><RoadScene /></Scene>
        <TitleCard title={t('say.short')} copy={t('recap.shortCopy')}>
          <Card style={{ padding: 0, gap: spacing.md }}>
            <LinkRow label={t('recap.duration', { duration: duration(end - trip.startedAt) })} />
            {toTrips}
          </Card>
        </TitleCard>
        <DriveFooter tripId={trip.id} />
      </>,
    );
  }

  const worst = [...counted].reverse().find((m) => m.pose === 'drowsy') ?? counted[counted.length - 1];
  const tip = worst?.pose;
  const quiet = !unscored && !moments.length && !gaps.length;
  return page(
    <>
      <Animated.View style={opening}>
        <Summary
          title={unscored ? t(short ? 'say.short' : 'recap.unwatched') : t(say.key, { n: say.n ?? 0 })}
          detail={passenger ? `${t('trips.passenger')} · ${tripDates(trip, end)}` : unscored && !short ? `${t('recap.unwatchedCopy')} ${tripDates(trip, end)}` : tripDates(trip, end)}
          score={passenger ? null : trip.score}
        >
          <TripPath moments={moments} gaps={gaps} startedAt={trip.startedAt} end={end} seed={trip.id} />
        </Summary>
      </Animated.View>
      {quiet ? (
        <>
          <Scene><Car face="ok" height={140} /></Scene>
          <TitleCard title={t('recap.noAlerts')} copy={t('recap.noAlertsCopy')}>{toTrips}</TitleCard>
        </>
      ) : (
        <ListCard>
          {passenger ? (
            <LinkRow icon="person" label={t('recap.driving')} detail={t('recap.drivingSub')} onPress={() => setPassenger(trip.id, false)} />
          ) : (
            <LinkRow icon="trips" label={t('recap.why')} onPress={() => router.push({ pathname: '/trips/score', params })} />
          )}
          {gaps.map((g) => (
            <LinkRow key={g.from} icon="info" label={t('recap.gapAt', { time: formatTime(g.from) })} onPress={() => replay((g.from - trip.startedAt) / Math.max(1, end - trip.startedAt))} />
          ))}
        </ListCard>
      )}
      {alerts.length ? (
        <ListCard title={alertCount(alerts.length)}>
          {alerts.map((m) => (
            <EventRow key={m.id} moment={m} detail={wrong.has(m.id) ? t('recap.wrong') : undefined} onPress={() => review(m)} />
          ))}
        </ListCard>
      ) : null}
      {emergencies.length ? (
        <ListCard title={t('recap.emergencies')}>
          {emergencies.map((m) => (
            <EventRow key={m.id} moment={m} detail={emergencyDetail(m)} onPress={() => replay(m.at)} />
          ))}
        </ListCard>
      ) : null}
      {tip && worst ? <Coach title={`recap.${tip}Tip`} copy={t(`recap.${tip}At`, { n: Math.max(1, Math.round((worst.t - trip.startedAt) / 60_000)) })} /> : null}
      <Card style={{ gap: spacing.sm }}>
        <Button title={t('recap.replay')} icon="play" variant="secondary" onPress={() => replay()} />
        <Button title={t('trips.clips')} variant="secondary" onPress={() => router.push('/trips/clips')} />
      </Card>
      <DriveFooter tripId={trip.id} />
    </>,
  );
}
