/**
 * What the trip screens say and draw about a drive, from the saved events only. The app stores
 * alert onsets, not a steadiness signal, so nothing here claims more than "an alert happened then".
 */
import type { StringKey } from '@/i18n';
import type { AlertPattern } from '@/pi/types';

import type { Trip, TripEvent } from './model';
import type { Monitoring } from '@/state/db-api';

export type Pose = 'away' | 'drowsy' | 'phone' | 'other';
export type Moment = {
  id: number;
  t: number;
  /** Position in the drive, 0…1. */
  at: number;
  pose: Pose;
  pattern: Exclude<AlertPattern, 'none'>;
  title: StringKey;
};
export type Say = { key: StringKey; n?: number };

const POSE_TITLE: Record<Pose, StringKey> = {
  away: 'moment.away',
  drowsy: 'moment.drowsy',
  phone: 'moment.phone',
  other: 'moment.other',
};

export const poseOf = (reason: string | null): Pose =>
  !reason ? 'other' : /phone/.test(reason) ? 'phone' : /drowsy/.test(reason) ? 'drowsy' : /distract/.test(reason) ? 'away' : 'other';

export function moments(events: TripEvent[], startedAt: number, endedAt: number): Moment[] {
  const span = Math.max(1, endedAt - startedAt);
  const out: Moment[] = [];
  for (const e of events) {
    const base = { id: e.id, t: e.t, at: Math.min(1, Math.max(0, (e.t - startedAt) / span)) };
    if (e.kind === 'alert' && e.value !== 'none') {
      const pose = poseOf(e.detail);
      out.push({ ...base, pose, pattern: e.value as Moment['pattern'], title: POSE_TITLE[pose] });
    } else if (e.kind === 'crash' || e.kind === 'unresponsive' || e.kind === 'sos') {
      out.push({ ...base, pose: 'other', pattern: 'max', title: `moment.${e.kind}` });
    }
  }
  return out.sort((a, b) => a.t - b.t);
}

/** One plain sentence for the drive: the most serious kind of alert, and how often. */
export function tripSay(trip: Trip, ms: Moment[], gaps: boolean): Say {
  if (trip.endedAt === null) return { key: 'trips.inProgress' };
  for (const key of ['moment.crash', 'moment.unresponsive', 'moment.sos'] as const) {
    if (ms.some((m) => m.title === key)) return { key };
  }
  for (const pose of ['drowsy', 'phone', 'away', 'other'] as const) {
    const hits = ms.filter((m) => m.pose === pose);
    if (!hits.length) continue;
    if (pose === 'drowsy' && hits.every((m) => m.at >= 0.66)) return { key: 'say.drowsyEnd' };
    return { key: hits.length === 1 ? `say.${pose}One` : `say.${pose}`, n: hits.length };
  }
  if (trip.score === null) return { key: 'say.short' };
  // a lost link means part of the drive was not watched: do not call it steady
  return { key: gaps ? 'say.none' : 'say.steady' };
}

export type Usual = { lo: number; hi: number } | null;

/** "Usual" is the lowest to highest weekly score of the earlier weeks; it needs at least two of them. */
export function usualRange(weeks: { score: number | null }[]): Usual {
  const past = weeks.slice(0, -1).flatMap((w) => (w.score === null ? [] : [w.score]));
  return past.length < 2 ? null : { lo: Math.min(...past), hi: Math.max(...past) };
}

export type Gap = { from: number; to: number };

/** Stretches of the drive the unit was not watching. Older trips only have the lost-link events. */
export function gapsOf(events: TripEvent[], monitoring: Monitoring[]): Gap[] {
  if (monitoring.length) return monitoring.flatMap((m) => (m.gapUntil === null ? [] : [{ from: m.at, to: m.gapUntil }]));
  const out: Gap[] = [];
  let lost: number | null = null;
  for (const e of events) {
    if (e.kind === 'disconnected') lost ??= e.t;
    else if (e.kind === 'connected' && lost !== null) {
      out.push({ from: lost, to: e.t });
      lost = null;
    }
  }
  return out;
}

export function weekSay(weeks: { score: number | null }[]): StringKey {
  const now = weeks[weeks.length - 1]?.score ?? null;
  const usual = usualRange(weeks);
  if (now === null) return weeks.some((w) => w.score !== null) ? 'week.none' : 'week.empty';
  if (!usual) return 'week.early';
  return now < usual.lo ? 'week.below' : now > usual.hi ? 'week.above' : 'week.usual';
}
