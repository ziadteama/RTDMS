/** D3. Trip replay. */
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';

import { Car, faceFor, type Face } from '@/components/car';
import { TitleCard } from '@/components/flow';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { t } from '@/i18n';
import { stateOf, usePollPending } from '@/services/clips';
import { db, useDbQuery } from '@/state/db';
import { spacing } from '@/theme';
import type { Moment } from '@/trips/moments';
import { formatTime } from '@/utils/format';

import { alertCount, duration, EventRow, LinkRow, ListCard, Page, reasonText, tripDates, TripPath, useTrip } from './parts';
import { Scrubber } from './scrubber';

/** The marker counts as "at" an event within this share of the drive. */
const HIT = 0.03;
/** An incident and its clip belong to a moment this close to it. */
const CLIP_NEAR_MS = 60_000;

const faceOf = (m: Moment): Face =>
  m.pose === 'other' ? (m.pattern === 'max' ? 'max' : 'ok') : faceFor(m.pose === 'away' ? 'distracted' : m.pose, m.pattern);

export default function Replay() {
  const params = useLocalSearchParams<{ trip: string; at?: string }>();
  const { trip, end, moments, alerts, gaps, wrong, deductions } = useTrip(Number(params.trip));
  const incidents = useDbQuery(() => db.incidents(Number(params.trip)));
  const clips = useDbQuery(() => db.clips());
  const [at, setAt] = useState(() => {
    const v = Number(params.at ?? 0);
    return Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0;
  });
  usePollPending(incidents.map((i) => clips.find((c) => c.incidentId === i.piId)));
  if (!trip) return <Page title={t('replay.title')}><TitleCard title={t('recap.missing')} /></Page>;

  const span = Math.max(1, end - trip.startedAt);
  const share = (time: number) => Math.min(1, Math.max(0, (time - trip.startedAt) / span));
  const time = trip.startedAt + span * at;
  const hit = moments.reduce<Moment | null>((a, m) => (Math.abs(m.at - at) <= HIT && (!a || Math.abs(m.at - at) < Math.abs(a.at - at)) ? m : a), null);
  const gap = hit ? null : gaps.find((g) => at >= share(g.from) - HIT / 3 && at <= share(g.to));
  const clipFor = (moment: number) => {
    const near = incidents.find((i) => i.piId !== null && Math.abs(i.t - moment) <= CLIP_NEAR_MS);
    return near ? clips.find((c) => c.incidentId === near.piId) : undefined;
  };
  const clip = hit ? clipFor(hit.t) : undefined;
  const linked = incidents.filter((i) => clips.some((c) => c.incidentId === i.piId));

  const title = hit ? t(hit.title) : gap ? t('moment.gap') : at <= 0.005 ? t('moment.start') : at >= 0.995 ? t('moment.end') : t('moment.quiet');
  const heading = t('moment.at', { what: title, time: formatTime(hit ? hit.t : time) });
  const copy = hit
    ? alerts.includes(hit)
      ? `${reasonText(hit, deductions.find((d) => d.eventId === hit.id))} ${t(`alarm.${hit.pattern}`)}`
      : t(hit.title)
    : gap
      ? t('moment.gapWhy')
      : at <= 0.005
        ? t('moment.startWhy')
        : at >= 0.995
          ? t('moment.endWhy', { duration: duration(span), alerts: alertCount(alerts.length) })
          : t('moment.quietWhy');
  const openClip = (id: string) => router.push({ pathname: '/incident/[id]', params: { id: `pi:${id}` } });

  return (
    <Page title={t('replay.title')}>
      <Card style={{ paddingHorizontal: 0, gap: spacing.sm }}>
        <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter }}>{tripDates(trip, end)}</Text>
        <Scrubber
          at={at}
          onChange={setAt}
          stops={[...moments.map((m) => m.at), ...gaps.map((g) => share(g.from))]}
          label={t('replay.scrub')}
          valueText={heading}
          from={formatTime(trip.startedAt)}
          to={formatTime(end)}
        >
          <TripPath moments={moments} gaps={gaps} startedAt={trip.startedAt} end={end} seed={trip.id} cursor={at} />
        </Scrubber>
      </Card>
      <TitleCard title={heading} copy={copy}>
        <Car face={gap ? 'offline' : hit ? faceOf(hit) : 'drive'} height={120} />
      </TitleCard>
      {clip || (hit && alerts.includes(hit)) || gap || gaps.length ? (
        <ListCard>
          {hit && alerts.includes(hit) ? (
            <LinkRow icon="eye" label={t('replay.review')} onPress={() => router.push({ pathname: '/trips/alert', params: { trip: params.trip, event: String(hit.id) } })} />
          ) : null}
          {clip ? <LinkRow icon="play" label={t('replay.clip')} detail={t(`clips.at.${stateOf(clip)}`)} onPress={() => openClip(clip.incidentId)} /> : null}
          {gap ? <LinkRow icon="info" label={t('replay.checkUnit')} onPress={() => router.push('/health')} /> : null}
          {!hit && !gap && gaps.length ? <LinkRow icon="info" label={t('replay.seeGap')} detail={formatTime(gaps[0]!.from)} onPress={() => setAt(share(gaps[0]!.from))} /> : null}
        </ListCard>
      ) : null}
      {moments.length || gaps.length || linked.length ? (
        <ListCard title={alertCount(alerts.length)}>
          {moments.map((m) => (
            <EventRow key={m.id} moment={m} selected={hit?.id === m.id} detail={wrong.has(m.id) ? t('recap.wrong') : undefined} onPress={() => setAt(m.at)} />
          ))}
          {gaps.map((g) => (
            <LinkRow key={g.from} icon="info" label={t('moment.gap')} value={formatTime(g.from)} onPress={() => setAt(share(g.from))} />
          ))}
          {linked.map((i) => (
            <LinkRow key={i.id} icon="play" label={t('replay.clip')} value={formatTime(i.t)} onPress={() => openClip(i.piId!)} />
          ))}
        </ListCard>
      ) : null}
    </Page>
  );
}
