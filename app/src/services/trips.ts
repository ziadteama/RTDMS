/**
 * Trip recorder. A trip starts when the Pi connects and ends after it has been gone for 60 s
 * (short Wi-Fi drops stay in one trip). Everything recorded is a decision the Pi already made:
 * fusion alert onsets, the models' state onsets, eye-closure length and phone use as reported.
 * Score: trips/score.ts. Also the driver's feedback on it (FR-TRP-5, FR-ALT-6).
 */
import { driverState, isEscalation, type DriverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';
import { payloadTime } from '@/pi/time';
import { db } from '@/state/db';
import { useLive, type LiveState } from '@/state/live';
import { useSettings } from '@/state/settings';
import { EMPTY_SUMMARY, type TripSummary } from '@/trips/model';
import type { Pose } from '@/trips/moments';
import { deductionFor, judgeable, SCORE_VERSION, scoreOf, type Measure, type ScoreDeduction } from '@/trips/score';

import { applyRetention, deleteTrip } from './trips-data';

const END_AFTER_OFFLINE_MS = 60_000;
/** Opening the app next to the unit is not a drive: a shorter record with nothing in it is dropped. */
const MIN_TRIP_MS = 60_000;
/** Longer silences than this are not counted as watched time (the link is stale). */
const STALE_MS = 3_000;
/** Shorter blind spots (a look over the shoulder) are not listed as gaps. */
export const GAP_MS = 10_000;
const HR_EVERY_MS = 30_000;
const SAVE_EVERY_MS = 10_000;
const LOGGED_STATES: DriverState[] = ['phone', 'drowsy', 'warning', 'distracted', 'noFace'];
const POSE_OF_STATE: Partial<Record<DriverState, Pose>> = { drowsy: 'drowsy', warning: 'drowsy', distracted: 'away', phone: 'phone' };

/** One unbroken stretch of the same behaviour: what gets measured for an alert. */
type Spell = { pose: Pose; since: number; closureMs: number; events: number[]; endedAt: number | null };

let tripId: number | null = null;

/** The trip in progress, for incidents and manual SOS. */
export const currentTripId = () => tripId;

/** Saves the score (and the end) of a trip from what is stored. Safe to run again. */
export function finalizeTrip(id: number, endedAt?: number, summary?: TripSummary): void {
  const trip = db.getTrip(id);
  if (!trip) return;
  const s = summary ?? trip.summary;
  const end = endedAt ?? trip.endedAt ?? trip.startedAt + s.onlineS * 1000;
  // a trip recorded by an older app keeps the score it was given
  if (trip.scoreVersion !== SCORE_VERSION) db.saveTrip(id, { endedAt: end, summary: s });
  else db.saveTrip(id, { endedAt: end, summary: s, score: judgedScore(id, s, (end - trip.startedAt) / 1000) });
}

function dropIfEmpty(id: number): void {
  const trip = db.getTrip(id);
  if (!trip?.endedAt || trip.score !== null || trip.endedAt - trip.startedAt >= MIN_TRIP_MS || db.incidents(id).length) return;
  if (db.monitoring(id).some((m) => m.gapUntil !== null)) return;
  if (db.events(id).every((e) => e.kind === 'state' || e.kind === 'connected' || e.kind === 'disconnected')) deleteTrip(id);
}

function judgedScore(id: number, s: TripSummary, durationS: number): number | null {
  return judgeable(s.watchedS ?? 0, durationS) ? scoreOf(db.getTrip(id)?.deductions ?? [], db.events(id)) : null;
}

/**
 * "This was wrong" on one alert, or undoing it. Stays on the phone. Throws if it cannot be saved,
 * leaving the alert and the score as they were.
 */
export function disputeAlert(tripIdOf: number, eventId: number, disputed: boolean, note: string | null = null): void {
  const trip = db.getTrip(tripIdOf);
  const before = db.events(tripIdOf).find((e) => e.id === eventId);
  if (!trip || !before) throw new Error('No such alert');
  db.disputeEvent(eventId, disputed, note);
  if (trip.scoreVersion !== SCORE_VERSION || trip.score === null) return;
  try {
    db.saveTrip(tripIdOf, { score: scoreOf(trip.deductions ?? [], db.events(tripIdOf)) });
  } catch (e) {
    db.disputeEvent(eventId, before.disputed, before.note);
    throw e;
  }
}

/** "I was a passenger": the trip stays in the history and is left out of the driver's trends. */
export function setPassenger(id: number, passenger: boolean): void {
  db.saveTrip(id, { role: passenger ? 'passenger' : 'driver' });
}

export function startTripManager(): () => void {
  // A trip left open by a killed app is closed at its last recorded moment.
  const stale = db.openTrip();
  if (stale) {
    try {
      finalizeTrip(stale.id);
      dropIfEmpty(stale.id);
    } catch {
      // the recap offers to try again
    }
  }
  applyRetention();

  let summary: TripSummary = structuredClone(EMPTY_SUMMARY);
  let deductions: ScoreDeduction[] = [];
  let startedAt = 0;
  let lastAt = 0;
  let lastPattern: AlertPattern | null = null;
  let lastState: DriverState = 'offline';
  let lastHrAt = 0;
  let lastSaveAt = 0;
  let offlineSince: number | null = null;
  let unwatchedSince: number | null = null;
  let spell: Spell | null = null;
  let spells: Spell[] = [];

  const save = () => {
    if (tripId === null) return;
    db.saveTrip(tripId, {
      summary,
      scoreVersion: SCORE_VERSION,
      deductions,
      score: judgeable(summary.watchedS ?? 0, (Date.now() - startedAt) / 1000) ? scoreOf(deductions, db.events(tripId)) : null,
    });
    lastSaveAt = Date.now();
  };

  const measure = (sp: Spell, at: number) => {
    const evidence: Measure[] = [{ measure: 'duration', value: Math.round((at - sp.since) / 1000), unit: 's' }];
    if (sp.pose === 'drowsy' && sp.closureMs > 0) evidence.unshift({ measure: 'eyeClosure', value: Math.round(sp.closureMs / 100) / 10, unit: 's' });
    deductions = deductions.map((d) => (sp.events.includes(d.eventId) ? { ...d, evidence } : d));
  };

  const endSpell = (at: number) => {
    if (!spell) return;
    spell.endedAt = at;
    if (spell.events.length) {
      measure(spell, at);
      save();
    }
    spells = [...spells.slice(-3), spell];
    spell = null;
  };

  const watched = (on: boolean, at: number) => {
    if (tripId === null) return;
    if (!on) unwatchedSince ??= at;
    else if (unwatchedSince !== null) {
      if (at - unwatchedSince >= GAP_MS) db.addMonitoring(tripId, unwatchedSince, at);
      unwatchedSince = null;
    }
  };

  const end = (at: number) => {
    const id = tripId;
    if (id === null) return;
    try {
      // a lost link ends the trip at the moment it was lost, so there is no trailing gap
      watched(true, at);
      endSpell(at);
      save();
      finalizeTrip(id, at, summary);
      dropIfEmpty(id);
      applyRetention();
    } catch {
      // stays open in storage; the recap says it could not finish and offers to try again
    }
    tripId = null;
  };

  const onChange = (s: LiveState, prev: LiveState) => {
    const now = Date.now();
    if (s.connection === 'online') {
      if (tripId === null) {
        tripId = db.startTrip(now, useSettings.getState().demo);
        summary = { ...structuredClone(EMPTY_SUMMARY), watchedS: 0 };
        deductions = [];
        startedAt = lastAt = now;
        lastPattern = null;
        lastState = 'offline';
        offlineSince = null;
        unwatchedSince = now;
        spell = null;
        spells = [];
        save();
      } else if (offlineSince !== null) {
        db.addEvent(tripId, now, 'connected', '');
        offlineSince = null;
      }
    } else if (s.connection === 'offline' && prev.connection === 'online' && tripId !== null) {
      offlineSince = now;
      endSpell(now);
      watched(false, now);
      db.addEvent(tripId, now, 'disconnected', '');
      save();
    }
    if (tripId === null) return;
    if (offlineSince !== null) {
      if (now - offlineSince > END_AFTER_OFFLINE_MS) end(offlineSince);
      return;
    }

    if (s.status !== prev.status && s.status) {
      const dt = Math.min(STALE_MS, now - lastAt);
      lastAt = now;
      summary.onlineS += dt / 1000;
      const state = driverState(s.status, true);
      // no face, still starting, or a unit that reports no alerts: nothing was judged
      const seen = s.status.face && state !== 'noFace' && state !== 'starting' && s.alert !== null;
      watched(seen, now);
      if (seen) summary.watchedS = (summary.watchedS ?? 0) + dt / 1000;
      if (state === 'phone') summary.phoneMs += dt;
      const closure = s.status.drowsiness?.closure_ms ?? 0;
      if (closure > summary.longestClosureMs) summary.longestClosureMs = closure;
      if (state !== lastState && LOGGED_STATES.includes(state)) {
        summary.states[state] = (summary.states[state] ?? 0) + 1;
        db.addEvent(tripId, payloadTime(s.status, now), 'state', state);
      }
      lastState = state;
      const pose = POSE_OF_STATE[state];
      if (spell && spell.pose !== pose) endSpell(now);
      if (pose) {
        spell ??= { pose, since: now, closureMs: 0, events: [], endedAt: null };
        spell.closureMs = Math.max(spell.closureMs, closure);
      }
    }

    const pattern = s.alert?.pattern ?? null;
    if (pattern !== lastPattern) {
      if (pattern && pattern !== 'none' && isEscalation(lastPattern, pattern)) {
        summary.alerts[pattern]++;
        const t = payloadTime(s.alert!, now);
        const detail = s.alert!.reasons.join(', ');
        db.addEvent(tripId, t, 'alert', pattern, detail);
        const event = db.events(tripId).filter((e) => e.kind === 'alert').reduce((a, b) => (b.id > a.id ? b : a));
        const d = deductionFor(event);
        if (d) {
          deductions = [...deductions, d];
          // the alarm can sound just after the behaviour stopped
          const sp = spell?.pose === d.reason ? spell : [...spells].reverse().find((x) => x.pose === d.reason && now - x.endedAt! <= STALE_MS);
          if (sp) {
            sp.events.push(d.eventId);
            if (sp.endedAt !== null) measure(sp, sp.endedAt);
          }
          save();
        }
      }
      lastPattern = pattern;
    }

    const bpm = s.physio?.hr_bpm;
    if (useSettings.getState().saveTripHeartRate && s.physio !== prev.physio && bpm != null && now - lastHrAt >= HR_EVERY_MS) {
      lastHrAt = now;
      db.addHr(tripId, payloadTime(s.physio!, now), bpm);
    }
    if (now - lastSaveAt >= SAVE_EVERY_MS) save();
  };

  const unsub = useLive.subscribe(onChange);
  const timer = setInterval(() => onChange(useLive.getState(), useLive.getState()), 5_000);
  return () => {
    unsub();
    clearInterval(timer);
    end(offlineSince ?? Date.now());
  };
}
