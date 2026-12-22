/**
 * Keeping and removing trip data (FR-SET-4): the retention settings, delete and export. Nothing
 * linked to an SOS that is still running is ever removed, and if that cannot be checked nothing is.
 */
import { db } from '@/state/db';
import { useSettings } from '@/state/settings';

import { removeClipFiles, writeExport } from './clips-files';
import { active, snapshots } from './sos-controller';

export type Protected = { trips: Set<number>; clips: Set<string> };

/** null = the SOS state cannot be read, so nothing may be deleted. */
export function sosProtected(): Protected | null {
  try {
    const open = new Set(snapshots().filter(active).map((s) => s.id));
    const linked = db.incidents().filter((i) => open.has(i.id) || i.outcome === 'pending');
    return {
      trips: new Set(linked.flatMap((i) => (i.tripId === null ? [] : [i.tripId]))),
      clips: new Set(linked.flatMap((i) => (i.piId === null ? [] : [i.piId]))),
    };
  } catch {
    return null;
  }
}

/** Removes a trip with its clips. False when an active SOS keeps it. */
export function deleteTrip(id: number, keep = sosProtected()): boolean {
  if (!keep || keep.trips.has(id)) return false;
  const clips = db.clips().filter((c) => c.tripId === id);
  if (clips.some((c) => keep.clips.has(c.incidentId))) return false;
  for (const c of clips) removeClipFiles(c.incidentId);
  db.deleteTrip(id);
  return true;
}

/** For Settings: every trip and every clip on this phone, except those an active SOS needs. */
export function deleteAllTrips(): { kept: number } {
  const keep = sosProtected();
  let kept = 0;
  for (const trip of db.listTrips()) if (trip.endedAt === null || !deleteTrip(trip.id, keep)) kept++;
  for (const clip of db.clips()) {
    if (!keep || keep.clips.has(clip.incidentId)) continue;
    removeClipFiles(clip.incidentId);
    db.deleteClip(clip.incidentId);
  }
  return { kept };
}

const DAY = 86400_000;

/** Applies Settings → how long trips and clips are kept. */
export function applyRetention(now = Date.now()): void {
  const keep = sosProtected();
  if (!keep) return;
  const { tripRetention, clipRetention } = useSettings.getState();
  if (tripRetention !== 'untilDeleted') {
    for (const trip of db.listTrips()) {
      if (trip.endedAt !== null && now - trip.endedAt > tripRetention * DAY) deleteTrip(trip.id, keep);
    }
  }
  if (clipRetention === 'untilDeleted') return;
  for (const clip of db.clips()) {
    if (keep.clips.has(clip.incidentId) || clip.eventTime === null || now - clip.eventTime <= clipRetention * DAY) continue;
    if (clip.state === 'expired') db.deleteClip(clip.incidentId);
    else if (clip.path !== null || clip.downloaded > 0) {
      removeClipFiles(clip.incidentId);
      db.saveClip({ ...clip, state: 'unit', path: null, downloaded: 0 });
    }
  }
}

/** Settings that are credentials, pairing or measurements of the driver's face stay out of the file. */
const NOT_EXPORTED = ['relayKey', 'relayUrl', 'bleName', 'bleDeviceId', 'eyeCalibration', 'baseUrl'];

export function exportPayload(now = Date.now()) {
  const settings = Object.fromEntries(
    Object.entries(useSettings.getState()).filter(([k, v]) => typeof v !== 'function' && !NOT_EXPORTED.includes(k)),
  );
  const trips = db.listTrips().map((trip) => ({ ...trip, events: db.events(trip.id), monitoring: db.monitoring(trip.id) }));
  return { exportedAt: new Date(now).toISOString(), settings, trips };
}

/** For Settings: writes trips and settings (no clips, no heart rate) and returns the file to share. */
export function exportData(): string {
  return writeExport(JSON.stringify(exportPayload(), null, 2));
}
