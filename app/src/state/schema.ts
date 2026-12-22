import type { SQLiteDatabase } from 'expo-sqlite';

// Unversioned installs already have these four tables.
export const originalSchema = `
CREATE TABLE IF NOT EXISTS trips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at INTEGER NOT NULL,
  ended_at INTEGER,
  demo INTEGER NOT NULL DEFAULT 0,
  score REAL,
  summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  t INTEGER NOT NULL,
  kind TEXT NOT NULL,
  value TEXT NOT NULL,
  detail TEXT
);
CREATE INDEX IF NOT EXISTS events_trip ON events(trip_id, t);
CREATE TABLE IF NOT EXISTS hr (
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  t INTEGER NOT NULL,
  bpm REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS hr_trip ON hr(trip_id, t);
CREATE TABLE IF NOT EXISTS incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  trip_id INTEGER,
  t INTEGER NOT NULL,
  data TEXT NOT NULL
);
`;

const migrations = [`
ALTER TABLE trips ADD COLUMN role TEXT NOT NULL DEFAULT 'driver';
ALTER TABLE trips ADD COLUMN scoreVersion INTEGER;
ALTER TABLE trips ADD COLUMN deductions TEXT;
ALTER TABLE events ADD COLUMN disputed INTEGER NOT NULL DEFAULT 0;
ALTER TABLE events ADD COLUMN note TEXT;
CREATE TABLE monitoring (
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  at INTEGER NOT NULL,
  gapUntil INTEGER CHECK (gapUntil >= at)
);
CREATE INDEX monitoring_trip ON monitoring(trip_id, at);
CREATE TABLE clips (
  incidentId TEXT PRIMARY KEY NOT NULL,
  tripId INTEGER REFERENCES trips(id) ON DELETE CASCADE,
  kind TEXT, eventTime INTEGER, size INTEGER, downloaded INTEGER NOT NULL,
  path TEXT, state TEXT NOT NULL, expiresAt INTEGER
);
CREATE TABLE contact_info (
  id TEXT PRIMARY KEY NOT NULL,
  role TEXT NOT NULL, active INTEGER NOT NULL, enrolment TEXT NOT NULL, lastTest TEXT
);
`];

export function migrate(sql: SQLiteDatabase) {
  sql.execSync('PRAGMA foreign_keys = ON; PRAGMA journal_mode = WAL;');
  const version = sql.getFirstSync<{ user_version: number }>('PRAGMA user_version')!.user_version;
  if (version >= migrations.length) return;
  sql.withTransactionSync(() => {
    if (version === 0) sql.execSync(originalSchema);
    for (let i = version; i < migrations.length; i++) {
      sql.execSync(migrations[i]!);
      sql.execSync(`PRAGMA user_version = ${i + 1}`);
    }
  });
}
