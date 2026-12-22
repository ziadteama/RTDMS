import { openDatabaseSync } from 'expo-sqlite';

import { EMPTY_SUMMARY, type Incident, type TripSummary } from '@/trips/model';

import { bump, type Db, type StoredTrip, type StoredEvent, type Clip, type ContactInfo } from './db-api';

import { migrate } from './schema';

export { useDbQuery, useDbVersion } from './db-api';

const sql = openDatabaseSync('sahi.db');
migrate(sql);

type TripRow = Pick<StoredTrip, 'role' | 'scoreVersion'> & { deductions: string | null; id: number; started_at: number; ended_at: number | null; demo: number; score: number | null; summary: string };
const toTrip = (r: TripRow): StoredTrip => ({
  role: r.role,
  scoreVersion: r.scoreVersion,
  deductions: r.deductions ? JSON.parse(r.deductions) : null,
  id: r.id,
  startedAt: r.started_at,
  endedAt: r.ended_at,
  demo: r.demo === 1,
  score: r.score,
  summary: { ...EMPTY_SUMMARY, ...(JSON.parse(r.summary) as TripSummary) },
});
type IncRow = { id: number; trip_id: number | null; t: number; data: string };
const toIncident = (r: IncRow): Incident => ({ ...(JSON.parse(r.data) as Omit<Incident, 'id'>), id: r.id });

export const db: Db = {
  startTrip(at, demo) {
    const r = sql.runSync('INSERT INTO trips (started_at, demo, summary) VALUES (?, ?, ?)', at, demo ? 1 : 0, JSON.stringify(EMPTY_SUMMARY));
    bump();
    return r.lastInsertRowId;
  },
  saveTrip(id, p) {
    sql.withTransactionSync(() => {
      if (p.role !== undefined) sql.runSync('UPDATE trips SET role = ? WHERE id = ?', p.role, id);
      if (p.scoreVersion !== undefined) sql.runSync('UPDATE trips SET scoreVersion = ? WHERE id = ?', p.scoreVersion, id);
      if (p.deductions !== undefined) sql.runSync('UPDATE trips SET deductions = ? WHERE id = ?', p.deductions ? JSON.stringify(p.deductions) : null, id);
      if (p.endedAt !== undefined) sql.runSync('UPDATE trips SET ended_at = ? WHERE id = ?', p.endedAt, id);
      if (p.score !== undefined) sql.runSync('UPDATE trips SET score = ? WHERE id = ?', p.score, id);
      if (p.summary) sql.runSync('UPDATE trips SET summary = ? WHERE id = ?', JSON.stringify(p.summary), id);
    });
    bump();
  },
  openTrip() {
    const r = sql.getFirstSync<TripRow>('SELECT * FROM trips WHERE ended_at IS NULL ORDER BY id DESC LIMIT 1');
    return r ? toTrip(r) : null;
  },
  listTrips: () => sql.getAllSync<TripRow>('SELECT * FROM trips ORDER BY started_at DESC').map(toTrip),
  getTrip(id) {
    const r = sql.getFirstSync<TripRow>('SELECT * FROM trips WHERE id = ?', id);
    return r ? toTrip(r) : null;
  },
  deleteTrip(id) {
    sql.withTransactionSync(() => {
      sql.runSync('DELETE FROM hr WHERE trip_id = ?', id);
      sql.runSync('DELETE FROM events WHERE trip_id = ?', id);
      sql.runSync('DELETE FROM incidents WHERE trip_id = ?', id);
      sql.runSync('DELETE FROM trips WHERE id = ?', id);
    });
    bump();
  },
  addEvent(tripId, t, kind, value, detail = null) {
    sql.runSync('INSERT INTO events (trip_id, t, kind, value, detail) VALUES (?, ?, ?, ?, ?)', tripId, t, kind, value, detail);
    bump();
  },
  events: (tripId) => sql.getAllSync<Omit<StoredEvent, 'disputed'> & { disputed: number }>(
    'SELECT id, trip_id AS tripId, t, kind, value, detail, disputed, note FROM events WHERE trip_id = ? ORDER BY t', tripId,
  ).map(r => ({ ...r, disputed: r.disputed === 1 })),
  disputeEvent(id, disputed, note = null) {
    sql.runSync('UPDATE events SET disputed = ?, note = ? WHERE id = ?', Number(disputed), note, id);
    bump();
  },
  addMonitoring(tripId, at, gapUntil = null) {
    sql.runSync('INSERT INTO monitoring VALUES (?, ?, ?)', tripId, at, gapUntil);
    bump();
  },
  monitoring: tripId => sql.getAllSync('SELECT at, gapUntil FROM monitoring WHERE trip_id = ? ORDER BY at', tripId),
  saveClip(c) {
    sql.runSync(`INSERT OR REPLACE INTO clips
      (incidentId, tripId, kind, eventTime, size, downloaded, path, state, expiresAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      c.incidentId, c.tripId, c.kind, c.eventTime, c.size, c.downloaded, c.path, c.state, c.expiresAt);
    bump();
  },
  clips: () => sql.getAllSync<Clip>('SELECT * FROM clips ORDER BY eventTime DESC'),
  deleteClip(id) {
    sql.runSync('DELETE FROM clips WHERE incidentId = ?', id);
    bump();
  },
  saveContact(c) {
    sql.runSync('INSERT OR REPLACE INTO contact_info (id, role, active, enrolment, lastTest) VALUES (?, ?, ?, ?, ?)',
      c.id, c.role, Number(c.active), c.enrolment, c.lastTest ? JSON.stringify(c.lastTest) : null);
    bump();
  },
  contact(id) {
    const c = sql.getFirstSync<Omit<ContactInfo, 'active' | 'lastTest'> & { active: number; lastTest: string | null }>(
      'SELECT * FROM contact_info WHERE id = ?', id);
    return c && { ...c, active: c.active === 1, lastTest: c.lastTest ? JSON.parse(c.lastTest) : null };
  },
  deleteContact(id) {
    sql.runSync('DELETE FROM contact_info WHERE id = ?', id);
    bump();
  },
  addHr(tripId, t, bpm) {
    sql.runSync('INSERT INTO hr (trip_id, t, bpm) VALUES (?, ?, ?)', tripId, t, bpm);
  },
  hr: (tripId) => sql.getAllSync<{ t: number; bpm: number }>('SELECT t, bpm FROM hr WHERE trip_id = ? ORDER BY t', tripId),
  deleteHr() {
    sql.runSync('DELETE FROM hr');
    bump();
  },
  addIncident(i, localId) {
    const r = sql.runSync('INSERT INTO incidents (id, trip_id, t, data) VALUES (?, ?, ?, ?)', localId ?? null, i.tripId, i.t, JSON.stringify(i));
    bump();
    return r.lastInsertRowId;
  },
  saveIncident(id, patch) {
    const cur = sql.getFirstSync<IncRow>('SELECT * FROM incidents WHERE id = ?', id);
    if (!cur) return;
    const next = { ...toIncident(cur), ...patch };
    const { id: _id, ...data } = next;
    sql.runSync('UPDATE incidents SET data = ? WHERE id = ?', JSON.stringify(data), id);
    bump();
  },
  getIncident(id) {
    const r = sql.getFirstSync<IncRow>('SELECT * FROM incidents WHERE id = ?', id);
    return r ? toIncident(r) : null;
  },
  incidents: (tripId) =>
    (tripId === undefined
      ? sql.getAllSync<IncRow>('SELECT * FROM incidents ORDER BY t DESC')
      : sql.getAllSync<IncRow>('SELECT * FROM incidents WHERE trip_id = ? ORDER BY t DESC', tripId)
    ).map(toIncident),
  deleteDemo() {
    sql.execSync('DELETE FROM incidents WHERE trip_id IN (SELECT id FROM trips WHERE demo = 1); DELETE FROM trips WHERE demo = 1;');
    bump();
  },
  wipe() {
    sql.execSync('DELETE FROM clips; DELETE FROM contact_info; DELETE FROM events; DELETE FROM hr; DELETE FROM incidents; DELETE FROM trips;');
    bump();
  },
};
