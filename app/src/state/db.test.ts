import { openDatabaseSync } from "expo-sqlite";
import { migrate, originalSchema } from "./schema";
import type { Db } from './db-api';

import { db as webDb } from './db.web';

const { db } = jest.requireActual<{ db: Db }>('./db.ts');

// Exercise the production SQL against real SQLite, including foreign keys and transactions.
jest.mock('expo-sqlite', () => {
  const { DatabaseSync } = jest.requireActual('node:sqlite');
  const sql = new DatabaseSync(':memory:');
  return { openDatabaseSync: () => ({
    execSync: (query: string) => sql.exec(query),
    runSync: (query: string, ...params: unknown[]) => {
      const result = sql.prepare(query).run(...params);
      return { ...result, lastInsertRowId: Number(result.lastInsertRowid) };
    },
    getFirstSync: (query: string, ...params: unknown[]) => sql.prepare(query).get(...params) ?? null,
    getAllSync: (query: string, ...params: unknown[]) => sql.prepare(query).all(...params),
    withTransactionSync: (run: () => void) => {
      sql.exec('BEGIN');
      try { run(); sql.exec('COMMIT'); } catch (error) { sql.exec('ROLLBACK'); throw error; }
    },
  }) };
});

test.each([['SQLite', db], ['web', webDb]] as const)('%s deletes all per-trip rows only for the selected trip', (_, store) => {
  store.wipe();
  const id = store.startTrip(1, false);
  const other = store.startTrip(2, false);
  for (const tripId of [id, other]) {
    store.addHr(tripId, 3, 70);
    store.addEvent(tripId, 3, 'sos', '1');
    store.addIncident({ tripId, t: 3, kind: 'manual', gPeak: null, lat: null, lon: null,
      piId: null, outcome: 'cancelled', checks: null, motion: [], clipPath: null, smsSent: 0, called: null });
  }
  store.deleteTrip(id);
  expect(store.getTrip(id)).toBeNull();
  expect(store.hr(id)).toEqual([]);
  expect(store.events(id)).toEqual([]);
  expect(store.incidents(id)).toEqual([]);
  expect(store.hr(other)).toHaveLength(1);
  expect(store.events(other)).toHaveLength(1);
  expect(store.incidents(other)).toHaveLength(1);
});

test('upgrades populated version zero once and rolls back an interrupted migration', () => {
  const sql = openDatabaseSync('sahi.db');
  sql.execSync(`DROP TABLE monitoring; DROP TABLE clips; DROP TABLE contact_info;
    DROP TABLE events; DROP TABLE hr; DROP TABLE trips; DROP TABLE incidents;
    PRAGMA user_version = 0; PRAGMA foreign_keys = OFF;
    ${originalSchema}
    INSERT INTO trips (started_at, score, summary) VALUES (12, 84, '{}');
    INSERT INTO events (trip_id, t, kind, value) VALUES (1, 15, 'alert', 'max');
    INSERT INTO hr VALUES (1, 15, 70);
    INSERT INTO incidents VALUES (1, 1, 15, '{"kind":"manual"}');
    CREATE TABLE clips (id TEXT);`);
  expect(() => migrate(sql)).toThrow(/clips/);
  expect(sql.getFirstSync('PRAGMA user_version')).toEqual({ user_version: 0 });
  expect(sql.getFirstSync('PRAGMA foreign_keys')).toEqual({ foreign_keys: 1 });
  sql.execSync('DROP TABLE clips');
  migrate(sql);
  migrate(sql);
  expect(sql.getFirstSync('PRAGMA user_version')).toEqual({ user_version: 1 });
  expect(db.getTrip(1)).toMatchObject({ score: 84, scoreVersion: null, role: 'driver', deductions: null });
  expect(db.events(1)[0]).toMatchObject({ disputed: false, note: null, value: 'max' });
  expect(db.hr(1)).toEqual([{ t: 15, bpm: 70 }]);
  expect(db.getIncident(1)?.kind).toBe('manual');
  expect(() => db.addMonitoring(999, 1)).toThrow(/FOREIGN KEY/);
});

test.each([['SQLite', db], ['web', webDb]] as const)('%s stores evidence, disputes, monitoring, downloads and contact status', (_, store) => {
  store.wipe();
  const tripId = store.startTrip(1, true);
  store.addEvent(tripId, 2, 'alert', 'repeated');
  const eventId = store.events(tripId)[0]!.id;
  const deductions = [{ eventId, reason: 'closure', points: 3, evidence: [{ measure: 'duration', value: 2, unit: 's' }] }];
  store.saveTrip(tripId, { score: 97, scoreVersion: 2, deductions, role: 'passenger' });
  expect(store.getTrip(tripId)).toMatchObject({ scoreVersion: 2, score: 97, role: 'passenger', deductions });
  store.disputeEvent(eventId, true, 'parked');
  expect(store.events(tripId)[0]).toMatchObject({ disputed: true, note: 'parked' });
  store.disputeEvent(eventId, false);
  expect(store.events(tripId)[0]).toMatchObject({ disputed: false, note: null });
  store.addMonitoring(tripId, 2, 5);
  store.addMonitoring(tripId, 1);
  expect(store.monitoring(tripId)).toEqual([{ at: 1, gapUntil: null }, { at: 2, gapUntil: 5 }]);
  const clip = { incidentId: 'a', tripId, eventTime: 2, kind: 'alert', size: 30, downloaded: 10,
    path: 'partial', state: 'paused', expiresAt: null } as const;
  store.saveClip(clip);
  store.saveClip({ ...clip, downloaded: 20 });
  expect(store.clips()).toEqual([{ ...clip, downloaded: 20 }]);
  const info = { id: '1', role: 'sms', active: false, enrolment: 'unknown', lastTest: { at: 3, result: 'unknown' } } as const;
  store.saveContact(info);
  store.deleteDemo();
  expect(store.monitoring(tripId)).toEqual([]);
  expect(store.clips()).toEqual([]);
  expect(store.contact('1')).toEqual(info);
  store.deleteContact('1');
  expect(store.contact('1')).toBeNull();
  store.saveContact(info);
  store.saveClip({ ...clip, tripId: null });
  store.wipe();
  expect(store.contact('1')).toBeNull();
  expect(store.clips()).toEqual([]);
});

test.each([['SQLite', db], ['web', webDb]] as const)('%s deletes heart rate and keeps the drives', (_, store) => {
  store.wipe();
  const id = store.startTrip(1, false);
  store.addHr(id, 2, 70);
  store.deleteHr();
  expect(store.hr(id)).toEqual([]);
  expect(store.getTrip(id)).not.toBeNull();
});
