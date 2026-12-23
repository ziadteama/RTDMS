// SAH-7 / FR-SOS-1,4,5,7. Native persistence precedes SQLite, the Pi queue and navigation.
import { AppState, Alert, Linking, Platform } from 'react-native';
import type { SosSnapshot } from '@modules/sahi-native';
import { router } from 'expo-router';

import SahiNative from '@modules/sahi-native';
import { t } from '@/i18n';
import type { CrashEvent, MotionSample } from '@/crash/detector';
import { magnitudeG } from '@/crash/detector';
import { payloadTime } from '@/pi/time';
import { db } from '@/state/db';
import { useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { speak } from './alerts';
import { callNumber } from './call-target';
import { sosContacts } from './contact';
import { incidentClientId, incidentQueue } from './incident-delivery';
import { clearCloudJob, startCloudSos } from './sos-cloud';
import { active, allClear, command, retry, snapshots, startSos, watchSos } from './sos-controller';
import { currentTripId } from './trips';

export const SOS_NOTIFICATION_ID = 2001;
export const STAGE_TWO_DELAY_MS = 15_000;

const skippedCalls = new Set<number>();
/** "Cancel call" on the result screen: the messages stand, only the call is dropped. */
export function cancelCall(id: number): void {
  skippedCalls.add(id);
}

/** ~20 Hz |a| in g, enough to draw the impact. */
function downsample(motion: MotionSample[]): [number, number][] {
  const out: [number, number][] = [];
  let next = -Infinity;
  for (const s of motion)
    if (s.t >= next) {
      out.push([Math.round(s.t), Math.round(magnitudeG(s) * 100) / 100]);
      next = s.t + 50;
    }
  // keep the true peak
  const peak = motion.reduce<MotionSample | null>((a, s) => (!a || magnitudeG(s) > magnitudeG(a) ? s : a), null);
  if (peak) out.push([Math.round(peak.t), Math.round(magnitudeG(peak) * 100) / 100]);
  return out.sort((a, b) => a[0] - b[0]);
}

export function triggerSos(kind: 'crash' | 'manual' | 'unresponsive', e?: CrashEvent, motion: MotionSample[] = []): number {
  const live = useLive.getState();
  const tripId = currentTripId();
  // Without the phone's own crash event, a Pi emergency (unresponsive or vehicle crash) is timed by the Pi's alert.
  const at = e?.tImpact ?? (kind !== 'manual' && live.alert?.emergency ? payloadTime(live.alert) : Date.now());
  const uuid = incidentClientId();
  // A 48-bit UUID fragment in a range above the old timestamp-based IDs.
  const id = 2 ** 52 + Number.parseInt(uuid.replace(/-/g, '').slice(0, 12), 16);
  const { demo, sosCountdownSeconds, driverName } = useSettings.getState();
  let row: SosSnapshot;
  try {
    const contacts = sosContacts();
    row = startSos({ uuid, id, kind, seconds: sosCountdownSeconds, contacts: contacts ?? [],
      contactsUnavailable: contacts === null, fix: live.location, driver: driverName }, demo);
  } catch {
    Alert.alert(t('sos.error'));
    return -1;
  }
  if (row.uuid === uuid) {
    started.add(uuid);
    if (!demo) fresh.add(uuid);
    pendingHistory.set(uuid, () => {
      if (!db.getIncident(id)) db.addIncident({
        tripId, t: at, kind, gPeak: e?.gPeak ?? null, lat: live.location?.lat ?? null,
        lon: live.location?.lon ?? null, piId: null, outcome: 'pending', checks: e?.checks ?? null,
        motion: downsample(motion), clipPath: null, smsSent: 0, called: null,
      }, id);
      if (tripId !== null && !db.events(tripId).some((event) => event.value === String(id) && event.t === at)) {
        db.addEvent(tripId, at, kind === 'manual' ? 'sos' : kind, String(id), e ? String(e.gPeak) : null);
      }
      if (!demo && row.mirrored === undefined) void enqueueClip(uuid, id, at, e?.gPeak ?? null, live.location?.lat ?? null, live.location?.lon ?? null);
    });
    saveHistory(row);
  }

  if (row.uuid === uuid && kind !== 'manual') try {
    SahiNative?.notify(SOS_NOTIFICATION_ID, 'sos', t(kind === 'unresponsive' ? 'sos.unresponsive' : 'sos.crash'), t('sos.notifBody'), `sahi://sos?incident=${row.id}`);
  } catch { /* Native scheduling already protects the countdown. */ }
  router.push({ pathname: '/sos', params: { incident: String(row.id) } });
  return row.id;
}

async function enqueueClip(uuid: string, localId: number, at: number, peak: number | null, lat: number | null, lon: number | null) {
  try {
    await incidentQueue.enqueue({ client_id: uuid, localId, t_crash: at, g_peak: peak ?? 0, lat, lon });
    SahiNative?.mirroredSos?.(uuid);
    await incidentQueue.flush();
  } catch {
    // A pending native record or the persisted queue will be retried on resume.
  }
}

const pendingHistory = new Map<string, () => void>();
let historyRetry: ReturnType<typeof setTimeout> | undefined;

function retryHistory() {
  historyRetry ??= setTimeout(() => {
    historyRetry = undefined;
    try {
      const rows = snapshots();
      for (const uuid of pendingHistory.keys()) {
        if (!rows.some((r) => r.uuid === uuid)) pendingHistory.delete(uuid);
      }
      rows.forEach(saveHistory);
    } catch { retryHistory(); }
  }, 5_000);
}

function saveHistory(row: SosSnapshot) {
  try {
    pendingHistory.get(row.uuid)?.();
    pendingHistory.delete(row.uuid);
    mirror(row);
  } catch { retryHistory(); }
}

const fresh = new Set<string>();
const started = new Set<string>();
/** A countdown this run of the app did not start was recovered after a restart. */
export const startedHere = (uuid: string) => started.has(uuid);
export function sentCount(row: SosSnapshot) {
  return row.archivedSent || row.contacts.filter(c => c.confirmed || c.state === 'SENT' || c.state === 'DELIVERED').length;
}

export function mirror(row: SosSnapshot) {
  const { id, stage, kind, trigger } = row;
  let incident = db.getIncident(id);
  if (!incident && (active(row) || row.mirrored === false)) {
    db.addIncident({ tripId: null, kind, t: trigger, gPeak: null, lat: null, lon: null, piId: null,
      outcome: 'pending', checks: null, motion: [], clipPath: null, smsSent: 0, called: null }, id);
    incident = db.getIncident(id);
  }
  if (!incident) return;
  if (row.mirrored === false && !incident.piId) {
    // Also repairs a kill between the native commit and the JS queue write.
    void enqueueClip(row.uuid, id, incident.t, incident.gPeak, incident.lat, incident.lon);
  }
  const smsSent = Math.max(incident.smsSent, sentCount(row));
  const outcome = active(row) ? 'pending' : stage === 'CANCELLED' ? 'cancelled' : smsSent ? 'sent'
    : row.demo || row.archivedUnknown || row.contacts.some(c => c.state !== 'FAILED') ? 'unknown' : 'failed';
  if (stage === 'CANCELLED') fresh.delete(row.uuid);
  if (incident.smsSent !== smsSent || incident.outcome !== outcome) db.saveIncident(id, { smsSent, outcome });
}

/** An SOS that finished while the app was dead: its result has never been shown. */
function unseen(row: SosSnapshot) {
  if (row.stage !== 'DISPATCHED' || row.demo || row.cleared || (!row.contacts.length && !row.contactsUnavailable)) return false;
  const incident = db.getIncident(row.id);
  return incident ? incident.outcome === 'pending' : row.mirrored === false;
}

export function observeEmergencies() {
  let cold = true;
  let recovered: string | undefined;
  const sync = (resume = false) => {
    try {
      const previous = resume ? snapshots().find(active) : undefined;
      const rows = snapshots(resume);
      let missed: SosSnapshot | undefined;
      if (cold) { try { missed = rows.findLast(unseen); } catch { /* History can recover independently. */ } }
      cold = false;
      rows.forEach(saveHistory);
      if (!rows.some(active)) SahiNative?.cancel(SOS_NOTIFICATION_ID);
      // An expired incident can finish inside resume. Open its result as well.
      const row = rows.find(active) ?? rows.find(r => r.uuid === previous?.uuid);
      if (resume && row && useSettings.getState().onboarded) {
        recovered = row.uuid;
        router.navigate({ pathname: '/sos', params: { incident: String(row.id) } });
      } else if (row && !startedHere(row.uuid) && row.uuid !== recovered && useSettings.getState().onboarded) {
        // A recovered initial write can finish while JS stays alive.
        recovered = row.uuid;
        router.navigate({ pathname: '/sos', params: { incident: String(row.id) } });
      } else if (missed && useSettings.getState().onboarded) {
        router.navigate({ pathname: sentCount(missed) ? '/sos/recovered' : '/sos/delivery', params: { incident: String(missed.id) } });
      }
      if (resume) {
        // Pending history from older releases or interrupted demo sessions has no recoverable sender.
        for (const incident of db.incidents()) {
          if (incident.outcome === 'pending' && !rows.some(r => r.id === incident.id)) {
            db.saveIncident(incident.id, { outcome: 'unknown' });
            Alert.alert(t('sos.error'));
          }
        }
      }
    } catch { Alert.alert(t('sos.error')); }
  };
  const stop = watchSos(() => sync());
  const sub = AppState.addEventListener('change', state => { if (state === 'active') sync(true); });
  sync(true);
  const stopCloud = startCloudSos();
  return () => { stop(); stopCloud(); sub.remove(); };
}

export function control(uuid: string, cancel: boolean) {
  try {
    const row = command(uuid, cancel);
    if (row) saveHistory(row);
    return row;
  } catch { Alert.alert(t('sos.error')); }
}

/** FR-SOS-6. Also drops the optional call that might still be waiting. */
export function sendAllClear(uuid: string) {
  try {
    const row = allClear(uuid);
    if (row) {
      cancelCall(row.id);
      if (row.cleared) clearCloudJob(row.uuid);
      saveHistory(row);
    }
    return row;
  } catch { Alert.alert(t('sos.error')); }
}

export function retryContact(uuid: string, contactId: string) {
  try { return retry(uuid, contactId); }
  catch { Alert.alert(t('sos.error')); }
}

export type CallProgressState = 'none' | 'waiting' | 'starting' | 'calling' | 'failed' | 'cancelled';

export async function optionalCall(row: SosSnapshot, update: (state: CallProgressState, number: string) => void) {
  if (!fresh.delete(row.uuid) || row.demo || row.cleared || useSettings.getState().demo) return;
  const number = callNumber(useSettings.getState().callTarget, row.contacts);
  if (!number || !/^\+?\d{9,15}$/.test(number) || number === useSettings.getState().emergencyNumber) return;
  update('waiting', number);
  await new Promise<void>(resolve => setTimeout(resolve, STAGE_TWO_DELAY_MS));
  if (useSettings.getState().demo || skippedCalls.has(row.id) || !db.getIncident(row.id) || useSettings.getState().callTarget !== 'contact') return;
  update('starting', number);
  const called = await dial(number);
  if (called) db.saveIncident(row.id, { called: number });
  update(called ? 'calling' : 'failed', number);
}

/** Android: a real call on speakerphone without a tap. Elsewhere the dialer opens (needs a tap). */
async function dial(number: string): Promise<boolean> {
  if (SahiNative && Platform.OS === 'android') {
    try {
      await SahiNative.call(number, true);
      return true;
    } catch {
      return false;
    }
  }
  return Linking.openURL(`tel:${number}`).then(() => true, () => false);
}

export function announceCountdown(seconds: number): void {
  speak('voice.sos', { s: seconds });
}
