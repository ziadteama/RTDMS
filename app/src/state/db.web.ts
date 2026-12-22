// Web build (screenshots / UI checks): the same API kept in memory.
import { EMPTY_SUMMARY, type HrPoint, type Incident } from '@/trips/model';

import { bump, type Db, type StoredTrip, type StoredEvent, type Clip, type ContactInfo, type Monitoring } from './db-api';

export { useDbQuery, useDbVersion } from './db-api';

let trips: StoredTrip[] = [];
let events: StoredEvent[] = [];
let hr: (HrPoint & { tripId: number })[] = [];
let incidents: Incident[] = [];
const monitoring = new Map<number, Monitoring[]>();
const clips = new Map<string, Clip>();
const contacts = new Map<string, ContactInfo>();
let seq = 1;

export const db: Db = {
  startTrip(at, demo) {
    const id = seq++;
    trips.push({ role: 'driver', scoreVersion: null, deductions: null, id, startedAt: at, endedAt: null, demo, score: null, summary: structuredClone(EMPTY_SUMMARY) });
    bump();
    return id;
  },
  saveTrip(id, p) {
    trips = trips.map((t) => (t.id === id ? { ...t, ...p } : t));
    bump();
  },
  openTrip: () => [...trips].reverse().find((t) => t.endedAt === null) ?? null,
  listTrips: () => [...trips].sort((a, b) => b.startedAt - a.startedAt),
  getTrip: (id) => trips.find((t) => t.id === id) ?? null,
  deleteTrip(id) {
    monitoring.delete(id);
    for (const clip of clips.values()) if (clip.tripId === id) clips.delete(clip.incidentId);
    trips = trips.filter((t) => t.id !== id);
    events = events.filter((e) => e.tripId !== id);
    hr = hr.filter((h) => h.tripId !== id);
    incidents = incidents.filter((i) => i.tripId !== id);
    bump();
  },
  addEvent(tripId, t, kind, value, detail = null) {
    events.push({ disputed: false, note: null, id: seq++, tripId, t, kind, value, detail });
    bump();
  },
  events: (tripId) => events.filter((e) => e.tripId === tripId).sort((a, b) => a.t - b.t),
  disputeEvent(id, disputed, note = null) {
    events = events.map(e => e.id === id ? { ...e, disputed, note } : e);
    bump();
  },
  addMonitoring(id, at, gapUntil = null) {
    const rows = monitoring.get(id) ?? [];
    rows.push({ at, gapUntil });
    monitoring.set(id, rows);
    bump();
  },
  monitoring: id => [...(monitoring.get(id) ?? [])].sort((a, b) => a.at - b.at),
  saveClip(c) { clips.set(c.incidentId, { ...c }); bump(); },
  clips: () => [...clips.values()].sort((a, b) => (b.eventTime ?? -Infinity) - (a.eventTime ?? -Infinity)),
  deleteClip(id) { clips.delete(id); bump(); },
  saveContact(c) { contacts.set(c.id, structuredClone(c)); bump(); },
  contact: id => contacts.get(id) ?? null,
  deleteContact(id) { contacts.delete(id); bump(); },
  addHr(tripId, t, bpm) {
    hr.push({ tripId, t, bpm });
  },
  hr: (tripId) => hr.filter((h) => h.tripId === tripId),
  deleteHr() {
    hr = [];
    bump();
  },
  addIncident(i, localId) {
    const id = localId ?? seq++;
    incidents.push({ ...i, id });
    bump();
    return id;
  },
  saveIncident(id, patch) {
    incidents = incidents.map((i) => (i.id === id ? { ...i, ...patch } : i));
    bump();
  },
  getIncident: (id) => incidents.find((i) => i.id === id) ?? null,
  incidents: (tripId) => incidents.filter((i) => tripId === undefined || i.tripId === tripId).sort((a, b) => b.t - a.t),
  deleteDemo() {
    for (const trip of trips) if (trip.demo) db.deleteTrip(trip.id);
  },
  wipe() {
    monitoring.clear();
    clips.clear();
    contacts.clear();
    trips = [];
    events = [];
    hr = [];
    incidents = [];
    bump();
  },
};
