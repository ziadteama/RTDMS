/**
 * Safety score, version 2 (FR-TRP-2). Plain words: app/docs/SCORING.md.
 *
 * A drive starts at 100. Every alert the unit raised takes a fixed number of points; the reason,
 * the time and what was measured are kept with it. Nothing the phone notices (crash, SOS, braking)
 * takes points. A drive the unit did not watch for long enough has no score.
 */
import type { AlertPattern } from '@/pi/types';
import type { Deduction, StoredEvent } from '@/state/db-api';

import { poseOf, type Pose } from './moments';

export const SCORE_VERSION = 2;
export const POINTS = { short_beep: 3, repeated: 6, continuous: 8, max: 12 } as const;
/** Seconds the unit must have watched, and the share of the drive, before it can be scored. */
export const MIN_WATCHED_S = 300;
export const MIN_WATCHED_SHARE = 0.5;

export type Measure = { measure: 'duration' | 'eyeClosure'; value: number; unit: 's' };
export type ScoreDeduction = Deduction & {
  eventId: number;
  t: number;
  /** Only the unit's alerts are scored; what the phone notices is listed apart and costs nothing. */
  source: 'unit';
  reason: Pose;
  pattern: Exclude<AlertPattern, 'none'>;
  evidence: Measure[];
};

export function deductionFor(event: { id: number; t: number; kind: string; value: string; detail: string | null }): ScoreDeduction | null {
  if (event.kind !== 'alert' || !(event.value in POINTS)) return null;
  const pattern = event.value as keyof typeof POINTS;
  return { eventId: event.id, t: event.t, source: 'unit', reason: poseOf(event.detail), pattern, points: POINTS[pattern], evidence: [] };
}

export const judgeable = (watchedS: number, durationS: number) =>
  watchedS >= MIN_WATCHED_S && watchedS >= durationS * MIN_WATCHED_SHARE;

/** 100 minus what the driver has not marked as wrong. */
export function scoreOf(deductions: Deduction[], events: Pick<StoredEvent, 'id' | 'disputed'>[]): number {
  const wrong = new Set(events.filter((e) => e.disputed).map((e) => e.id));
  const off = deductions.reduce((sum, d) => sum + (d.eventId !== null && wrong.has(d.eventId) ? 0 : d.points), 0);
  return Math.max(0, 100 - off);
}

type Scored = { startedAt: number; score: number | null; role?: 'driver' | 'passenger' };
/** Trips that count towards trends: finished or not, but driven by this driver and scored. */
export const counts = (t: Scored) => t.role !== 'passenger' && t.score !== null;
const mean = (trips: Scored[]) => Math.round(trips.reduce((s, t) => s + t.score!, 0) / trips.length);

export const ROLLING_DAYS = 14;
export const ROLLING_MIN_TRIPS = 3;

/** Average of the scored driver trips of the last 14 days; null when there are too few to mean anything. */
export function rollingScore(trips: Scored[], now: number): number | null {
  const from = now - ROLLING_DAYS * 86400_000;
  const recent = trips.filter((t) => counts(t) && t.startedAt >= from && t.startedAt <= now);
  return recent.length < ROLLING_MIN_TRIPS ? null : mean(recent);
}

/** Monday 00:00 local time of the week containing `t`. */
export function weekStart(t: number): number {
  const d = new Date(t);
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.getTime();
}

/** Average score per week for the last `weeks` weeks (oldest first), null for weeks with no score. */
export function weeklyTrend(
  trips: Scored[],
  now: number,
  weeks = 8,
): { week: number; score: number | null; trips: number }[] {
  const current = weekStart(now);
  const out = [];
  for (let i = weeks - 1; i >= 0; i--) {
    const d = new Date(current);
    d.setDate(d.getDate() - 7 * i);
    const week = d.getTime();
    const next = new Date(week);
    next.setDate(next.getDate() + 7);
    const scored = trips.filter((t) => t.startedAt >= week && t.startedAt < next.getTime() && counts(t));
    out.push({ week, trips: scored.length, score: scored.length ? mean(scored) : null });
  }
  return out;
}
