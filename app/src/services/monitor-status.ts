/**
 * While monitoring runs: keeps JS alive with the screen off, keeps the persistent notification
 * truthful (FR-DRV-6), and records a heartbeat so a monitoring gap is found and stored on the
 * trip (FR-SET-7, NFR-5).
 */
import { AppRegistry, AppState } from 'react-native';

import SahiNative from '@modules/sahi-native';
import { gpsLost } from '@/crash/arm-state';
import { t, translateReason } from '@/i18n';
import { driverState } from '@/pi/alert';
import { db } from '@/state/db';
import { setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';
import { kv } from '@/state/storage';

import { alertCategory, alertLine } from './alert-policy';
import { driveView } from './monitor-view';
import { LOCATION_TASK } from './monitor';
import { active, snapshots, watchSos } from './sos-controller';
import { currentTripId } from './trips';

export const BEAT_MS = 5000;
/** A silence longer than this was not monitoring. */
export const GAP_MS = 12_000;
export const STOP_NOTICE_MS = 60_000;
const KEY = 'sahi.heartbeat';

type Beat = { at: number; trip: number | null; online: boolean };

// The task never settles: while it runs React Native keeps timers firing in the background.
AppRegistry.registerHeadlessTask?.('SahiMonitor', () => () => new Promise<void>(() => {}));

function readBeat(): Beat | null {
  try {
    const b = JSON.parse(kv.getItem(KEY) as string) as Beat | null;
    return b && Number.isFinite(b.at) ? b : null;
  } catch {
    return null;
  }
}

/**
 * Stores a gap on the trip the last heartbeat belonged to. After a restart (`restarted`) only a
 * trip that never ended counts, so a normal trip end or a pause is never a gap. A unit that was
 * already gone at the last beat is a finished drive, not a gap.
 */
export function recordGap(now: number, restarted: boolean): boolean {
  const b = readBeat();
  if (!b || b.trip === null || !b.online || now - b.at <= GAP_MS) return false;
  const trip = db.getTrip(b.trip);
  if (!trip || trip.demo || (restarted && trip.endedAt !== null)) return false;
  db.addMonitoring(b.trip, b.at, now);
  return true;
}

/** True when the newest drive has a gap. */
export function lastDriveHasGap(): boolean {
  const last = db.listTrips()[0];
  return !!last && db.monitoring(last.id).some((m) => m.gapUntil !== null);
}

export function monitoringText(sos: boolean): [string, string] {
  const s = useLive.getState();
  const online = s.connection === 'online';
  const state = driverState(s.status, online);
  const view = driveView({
    sos, paused: false, serviceRefused: false, connection: s.connection, btOff: s.btOff, state,
    pattern: s.alert?.pattern ?? null, calibrationNeeded: false,
    noGps: useSettings.getState().crashDetection && gpsLost(s.gpsAt, Date.now()), gap: false,
  });
  if (view === 'sos') return [t('service.sos'), t('service.sosBody')];
  if (view === 'alert') {
    const reasons = s.alert!.reasons;
    const line = alertLine(s.alert!.pattern, alertCategory(reasons, state), state)!;
    return [t(line.big).replace('\n', ' '), line.why ? t(line.why) : reasons.map(translateReason).join(', ')];
  }
  if (!online) return [t('live.notConnected'), t('why.offline')];
  return [t('service.title'), view === 'noGps' ? t('service.noGps') : view === 'noFace' ? t('service.noFace') : t('service.body')];
}

function sosActive(): boolean {
  try { return snapshots().some(active); }
  catch { return false; } // observeEmergencies reports unavailable protection.
}

export function startMonitorStatus(): () => void {
  recordGap(Date.now(), true);
  kv.removeItem(KEY); // judged: the first beat must not judge it again
  SahiNative?.keepAlive(true);
  let shown = '';
  let missing = 0;

  const show = (force: boolean) => {
    const [title, body] = monitoringText(sosActive());
    if (!SahiNative || (!force && `${title}\n${body}` === shown)) return;
    shown = `${title}\n${body}`;
    // The service starts asynchronously: the first miss says nothing, the second says "stopped".
    const running = SahiNative.updateMonitoring(LOCATION_TASK, title, body, missing ? t('service.stopped') : '', t('service.stoppedBody'));
    if (!force) return;
    missing = running ? 0 : missing + 1;
    if (running || missing >= 2) setLive({ serviceRefused: !running });
  };

  const beat = () => {
    const now = Date.now();
    recordGap(now, false);
    kv.setItem(KEY, JSON.stringify({ at: now, trip: currentTripId(), online: useLive.getState().connection === 'online' } satisfies Beat));
    SahiNative?.armStopNotice(STOP_NOTICE_MS, t('service.stopped'), t('service.stoppedBody'));
    show(true);
  };

  const timer = setInterval(beat, BEAT_MS);
  const offLive = useLive.subscribe((s, prev) => {
    if (s.connection !== prev.connection || s.alert !== prev.alert || s.status !== prev.status) show(false);
  });
  const offSos = watchSos(() => show(false));
  const app = AppState.addEventListener('change', (state) => { if (state === 'active') beat(); });
  beat();

  return () => {
    clearInterval(timer);
    offLive();
    offSos();
    app.remove();
    // A deliberate stop. A pause is logged on the drive it interrupted, without an end: not a gap.
    const trip = currentTripId();
    if (useSettings.getState().paused && trip !== null) db.addMonitoring(trip, Date.now());
    kv.removeItem(KEY);
    SahiNative?.cancelStopNotice();
    SahiNative?.keepAlive(false);
    setLive({ serviceRefused: false });
  };
}
