/**
 * "Monitoring isn't working": decides when the phone says that nobody is watching the driver, instead
 * of staying silent as if all is well. Pure; services/notice.ts feeds it. Alarms stay the Pi's job.
 */
import { calibrationState } from './calibration-state';
import type { PiStatus } from './types';

/** Link lost, no pictures, lens covered, nobody visible, implausible eye reading, head turned too far. */
export type NoticeKind = 'unit' | 'camera' | 'covered' | 'face' | 'setup' | 'eyes';

/** The unit takes up to about 2 s to report a problem, so the driver hears within about 10 s. */
export const SHOW_AFTER_MS = 8_000;
export const CLEAR_AFTER_MS = 2_000;
export const ANNOUNCE_GAP_MS = 5 * 60_000;

export function monitoringProblem(status: PiStatus | null, online: boolean, wasOnline: boolean): NoticeKind | null {
  if (!online) return wasOnline ? 'unit' : null;
  if (!status) return null;
  const d = status.drowsiness;
  if (d?.state === 'starting' || calibrationState(d) === 'inProgress') return null;
  if (status.fps <= 0) return 'camera';
  if (status.camera_covered) return 'covered';
  if (!status.face) return 'face';
  if (!d) return null; // this unit does not watch the eyes at all
  if (d.state === 'unavailable') return 'setup';
  return d.closure_ms === null ? 'eyes' : null;
}

export type NoticeState = {
  /** Start of the current problem, whatever its kind. */
  since: number | null;
  /** Start of the current problem-free stretch while a notice is still up. */
  okSince: number | null;
  kind: NoticeKind | null;
  announced: boolean;
  announcedAt: number;
};
export const initialNotice: NoticeState = { since: null, okSince: null, kind: null, announced: false, announcedAt: -Infinity };

/** `mayAnnounce` is only asked when everything else allows it: moving, no alarm, no SOS running. */
export function stepNotice(
  prev: NoticeState, problem: NoticeKind | null, now: number, mayAnnounce: () => boolean,
): { state: NoticeState; announce: boolean } {
  if (!problem) {
    const okSince = prev.okSince ?? now;
    const cleared = prev.kind === null || now - okSince >= CLEAR_AFTER_MS;
    return { state: cleared ? { ...initialNotice, announcedAt: prev.announcedAt } : { ...prev, okSince }, announce: false };
  }
  const since = prev.since ?? now;
  const kind = prev.kind !== null || now - since >= SHOW_AFTER_MS ? problem : null;
  const announce = kind !== null && !prev.announced && now - prev.announcedAt >= ANNOUNCE_GAP_MS && mayAnnounce();
  return {
    state: { since, okSince: null, kind, announced: prev.announced || announce, announcedAt: announce ? now : prev.announcedAt },
    announce,
  };
}
