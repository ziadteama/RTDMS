import { create } from 'zustand';

import type { HrPoint, Incident, Trip, TripEvent, TripEventKind } from '@/trips/model';

// FR-TRP-2/5, FR-CLP-3. Measurements keep their units. Old trips have no version or evidence.
export type Deduction = {
  eventId: number | null;
  reason: string;
  points: number;
  evidence: { measure: string; value: number; unit: string }[];
};
export type StoredTrip = Trip & {
  role: 'driver' | 'passenger';
  scoreVersion: number | null;
  deductions: Deduction[] | null;
};
export type StoredEvent = TripEvent & { disputed: boolean; note: string | null };
export type Monitoring = { at: number; gapUntil: number | null };
export type Clip = {
  incidentId: string;
  tripId: number | null;
  kind: string | null;
  eventTime: number | null;
  size: number | null;
  downloaded: number;
  path: string | null;
  /** `pending` = the unit is still preparing the video; `unavailable` = there will never be one. */
  state: 'unit' | 'pending' | 'unavailable' | 'downloading' | 'paused' | 'downloaded' | 'expired' | 'failed' | 'unknown';
  expiresAt: number | null;
};
// Only the opaque contact ID crosses over from SecureStore.
export type ContactInfo = {
  id: string;
  role: 'sms' | 'smsAndApp';
  active: boolean;
  enrolment: 'unknown' | 'invited' | 'enrolled' | 'declined' | 'optedOut';
  lastTest: { at: number; result: 'sent' | 'delivered' | 'failed' | 'unknown' } | null;
};

/** Storage API shared by the SQLite build (db.ts) and the web build (db.web.ts). */
export type Db = {
  startTrip(at: number, demo: boolean): number;
  saveTrip(id: number, patch: Partial<Omit<StoredTrip, 'id' | 'startedAt' | 'demo'>>): void;
  openTrip(): StoredTrip | null;
  listTrips(): StoredTrip[];
  getTrip(id: number): StoredTrip | null;
  deleteTrip(id: number): void;
  addEvent(tripId: number, t: number, kind: TripEventKind, value: string, detail?: string | null): void;
  events(tripId: number): StoredEvent[];
  disputeEvent(id: number, disputed: boolean, note?: string | null): void;
  addMonitoring(tripId: number, at: number, gapUntil?: number | null): void;
  monitoring(tripId: number): Monitoring[];
  saveClip(clip: Clip): void;
  clips(): Clip[];
  deleteClip(incidentId: string): void;
  saveContact(info: ContactInfo): void;
  contact(id: string): ContactInfo | null;
  deleteContact(id: string): void;
  addHr(tripId: number, t: number, bpm: number): void;
  hr(tripId: number): HrPoint[];
  /** Removes every saved heart-rate reading; trips and scores stay. */
  deleteHr(): void;
  addIncident(i: Omit<Incident, 'id'>, localId?: number): number;
  saveIncident(id: number, patch: Partial<Omit<Incident, 'id'>>): void;
  getIncident(id: number): Incident | null;
  incidents(tripId?: number): Incident[];
  deleteDemo(): void;
  wipe(): void;
};

/** Bumped on every write so screens re-query (cheap: trips are few, queries are indexed). */
export const useDbVersion = create<{ v: number }>(() => ({ v: 0 }));
export const bump = () => useDbVersion.setState((s) => ({ v: s.v + 1 }));

/**
 * Re-run a storage query whenever the database changes. The version is passed to the query so
 * the React Compiler sees it as an input (an unused useMemo dependency gets optimized away).
 */
export function useDbQuery<T>(query: (version: number) => T): T {
  const v = useDbVersion((s) => s.v);
  return query(v);
}
