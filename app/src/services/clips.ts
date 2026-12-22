/**
 * The clip library (FR-CLP-1..3): what the unit holds, and resumable downloads over its Wi-Fi
 * (contracts/pi-link 1.8: single Range, If-Range with the strong ETag, bearer owner secret).
 */
import { useEffect } from 'react';
import { create } from 'zustand';

import { LOCK_KMH } from '@/screens/drive/use-driving-lock';
import { db } from '@/state/db';
import type { Clip } from '@/state/db-api';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { clipFiles, type ClipFiles } from './clips-files';
import { sosProtected } from './trips-data';

export const MB = 1_000_000;
/**
 * What is stored in a clip's state. `pending` (the unit is still recording it) and `unavailable`
 * (there will never be a video) come from pi-link 1.8 `clip_state`; `unknown` is an older unit that
 * did not say. The shared Clip type does not list the first two yet.
 */
export type ClipState = Clip['state'] | 'pending' | 'unavailable';
export const stateOf = (clip: Clip) => clip.state as ClipState;
const asStored = (state: ClipState) => state as Clip['state'];
const PENDING_POLL_MS = 3_000;
/** Room left on the phone after a download. */
const HEADROOM = 20 * MB;
const SAVE_EVERY_MS = 500;
const STALL_MS = 15_000;

/** Why the last attempt stopped, for the screen. Not kept across restarts. */
export type Problem = 'unreachable' | 'full' | 'space' | 'pair' | 'moving' | 'noVideo' | 'failed';
export const useClipProblems = create<Record<string, Problem | undefined>>(() => ({}));
const problem = (id: string, p: Problem | undefined) => useClipProblems.setState({ [id]: p });

const running = new Map<string, AbortController>();
const moving = () => (useLive.getState().speedKmh ?? 0) > LOCK_KMH;
const find = (id: string) => db.clips().find((c) => c.incidentId === id);
const patch = (id: string, p: Partial<Clip>) => {
  const clip = find(id);
  if (clip) db.saveClip({ ...clip, ...p });
};

type UnitItem = { id: string; t: number; size: number | null; expiresAt: number | null; video: ClipState };
const positive = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) && v >= 0 ? v : null);

export function parseUnitClips(value: unknown): UnitItem[] | null {
  if (!Array.isArray(value)) return null;
  return value.flatMap((i): UnitItem[] => {
    if (!i || typeof i.id !== 'string' || positive(i.t_crash) === null) return [];
    return [{ id: i.id, t: i.t_crash, size: positive(i.size_bytes), expiresAt: positive(i.expires_at_ms), video:
      i.clip_state === 'pending' || i.clip_state === 'unavailable' ? i.clip_state
      : i.clip_state === 'ready' || i.clip_ready === true ? 'unit'
      : 'unknown' }];
  });
}

/**
 * The unit serves incidents on port 8081 (the camera is on 8080). The mock unit and older runtimes
 * answer both on the configured address, so that stays the second choice.
 */
export function incidentBases(baseUrl: string): string[] {
  const own = baseUrl.replace(/:8080$/, ':8081');
  return own === baseUrl ? [baseUrl] : [own, baseUrl];
}
/** The address that answered last. */
let base: string | null = null;

type Fetch = typeof fetch;
const authorised = (token: string) => ({ Authorization: `Bearer ${token}` });

export type SyncResult = 'ok' | 'unreachable' | 'pair';

/** Puts the database in step with what is really on disk (the app may have been killed mid-download). */
export function reconcileClips(files: ClipFiles = clipFiles): void {
  for (const clip of db.clips()) {
    if (running.has(clip.incidentId)) continue;
    try {
      if (clip.state === 'downloaded' && files.doneSize(clip.incidentId) !== clip.size) {
        files.remove(clip.incidentId);
        db.saveClip({ ...clip, state: 'unit', path: null, downloaded: 0 });
      } else if (clip.state === 'downloading') {
        const have = files.partSize(clip.incidentId);
        db.saveClip({ ...clip, state: have ? 'paused' : 'unit', downloaded: have });
      }
    } catch {
      // no file system (web build): leave the row alone
    }
  }
}

/** Reads the unit's list into the library. */
export async function syncClips(now = Date.now(), get: Fetch = fetch): Promise<SyncResult> {
  if (useSettings.getState().demo) return 'ok';
  const token = useSecure.getState().piToken;
  if (!token) return 'pair';
  let items: UnitItem[] | null = null;
  for (const url of incidentBases(useSettings.getState().baseUrl)) {
    try {
      const res = await get(`${url}/incidents`, { headers: authorised(token), signal: AbortSignal.timeout(3000) });
      if (res.status === 401) return 'pair';
      if (!res.ok) continue;
      items = parseUnitClips(await res.json());
      if (!items) continue;
      base = url;
      break;
    } catch {
      // not at this address
    }
  }
  if (!items) return 'unreachable';
  const known = new Map(db.clips().map((c) => [c.incidentId, c]));
  const incidents = db.incidents();
  const listed = new Set<string>();
  for (const item of items) {
    listed.add(item.id);
    const old = known.get(item.id);
    const local = incidents.find((i) => i.piId === item.id);
    const tripId = local?.tripId ?? old?.tripId ?? null;
    const kept = old && (old.state === 'downloaded' || old.state === 'downloading' || old.state === 'paused');
    const expired = item.expiresAt !== null && item.expiresAt <= now;
    const next: Clip = {
      incidentId: item.id,
      tripId: tripId !== null && db.getTrip(tripId) ? tripId : null,
      kind: local?.kind ?? old?.kind ?? null,
      eventTime: local?.t ?? item.t,
      size: kept ? old.size : item.size,
      downloaded: kept ? old.downloaded : 0,
      path: kept ? old.path : null,
      state: kept ? old.state : asStored(expired ? 'expired' : item.video),
      expiresAt: item.expiresAt,
    };
    if (JSON.stringify(next) !== JSON.stringify(old)) db.saveClip(next);
  }
  for (const clip of known.values()) {
    if (!listed.has(clip.incidentId) && clip.state !== 'downloaded' && clip.state !== 'expired' && !running.has(clip.incidentId)) {
      removePartial(clip.incidentId);
      db.saveClip({ ...clip, state: 'expired', downloaded: 0, path: null });
    }
  }
  return 'ok';
}

function removePartial(id: string, files: ClipFiles = clipFiles) {
  try {
    files.remove(id);
  } catch {
    // nothing on disk
  }
}

const usedBytes = (except: string) =>
  db.clips().reduce((sum, c) => sum + (c.incidentId === except ? 0 : c.state === 'downloaded' ? (c.size ?? 0) : c.downloaded), 0);

/** MB on this phone, for the storage meter. */
export const usedMB = (clips: Clip[]) =>
  Math.ceil(clips.reduce((sum, c) => sum + (c.state === 'downloaded' ? (c.size ?? 0) : c.downloaded), 0) / MB);

export const isFull = (clips: Clip[], limitMB: number) => clips.length > 0 && usedMB(clips) >= limitMB;

type Deps = { fetch?: typeof fetch; files?: ClipFiles };

/**
 * Downloads or resumes one clip. Returns when it is done, paused or has failed; the clip row and
 * useClipProblems say which. Never leaves a partial file where the player would find it.
 */
export async function downloadClip(id: string, { fetch: get = fetch, files = clipFiles }: Deps = {}): Promise<void> {
  const clip = find(id);
  if (!clip || running.has(id) || !['unit', 'paused', 'failed'].includes(clip.state)) return;
  problem(id, undefined);
  if (moving()) return problem(id, 'moving');
  const token = useSecure.getState().piToken;
  if (!token) return problem(id, 'pair');
  const urls = incidentBases(useSettings.getState().baseUrl);
  const url = base && urls.includes(base) ? base : urls[0]!;

  const stop = new AbortController();
  running.set(id, stop);
  let have = 0;
  // stop when the car starts moving or the unit goes silent
  const unwatch = useLive.subscribe(() => {
    if (moving()) {
      problem(id, 'moving');
      stop.abort();
    }
  });
  let stall: ReturnType<typeof setTimeout> | undefined;
  const alive = () => {
    clearTimeout(stall);
    stall = setTimeout(() => {
      problem(id, 'unreachable');
      stop.abort();
    }, STALL_MS);
  };
  /** true = the space checks passed. */
  const fits = (total: number) => {
    const limit = useSettings.getState().clipLimitMB * MB;
    if (usedBytes(id) + total > limit) problem(id, 'full');
    else if (files.freeSpace() < total - have + HEADROOM) problem(id, 'space');
    else return true;
    return false;
  };
  try {
    have = files.partSize(id);
    const etag = files.etag(id);
    // without the version of the file we already have, its bytes cannot be trusted
    if (!etag) have = 0;
    if (clip.size !== null && !fits(clip.size)) return;
    patch(id, { state: 'downloading', downloaded: have });
    alive();
    const request = (from: number) =>
      get(`${url}/incidents/${encodeURIComponent(id)}/clip.mp4`, {
        headers: { ...authorised(token), ...(from ? { Range: `bytes=${from}-`, 'If-Range': etag! } : {}) },
        signal: stop.signal,
      });
    let res = await request(have);
    if (res.status === 416 && have) {
      // the part no longer matches the file: start over once
      files.remove(id);
      have = 0;
      res = await request(0);
    }
    if (stop.signal.aborted) return;
    if (res.status === 401) return problem(id, 'pair');
    if (res.status === 404) {
      // no video, or no longer there: the unit's list says which. Not a failed download.
      running.delete(id);
      removePartial(id, files);
      patch(id, { state: 'unit', downloaded: 0, path: null });
      return void (await syncClips(Date.now(), get));
    }
    let total: number;
    if (res.status === 206) {
      const range = /^bytes (\d+)-\d+\/(\d+)$/.exec(res.headers.get('content-range') ?? '');
      if (!range || Number(range[1]) !== have) return problem(id, 'failed');
      total = Number(range[2]);
    } else if (res.status === 200) {
      // the whole file again: the clip changed, or this is the first request
      have = 0;
      total = Number(res.headers.get('content-length') ?? clip.size ?? NaN);
    } else return problem(id, 'failed');
    if (!Number.isSafeInteger(total) || total <= 0 || !res.body) return problem(id, 'failed');
    if (!fits(total)) return;
    if (have === 0) {
      const tag = res.headers.get('etag');
      files.restart(id, tag?.startsWith('"') ? tag : null);
    }
    patch(id, { size: total, downloaded: have });

    const reader = res.body.getReader();
    let saved = Date.now();
    for (;;) {
      const { done, value } = await reader.read();
      if (stop.signal.aborted) return;
      if (done) break;
      alive();
      if (have + value.length > total) {
        files.remove(id);
        return problem(id, 'failed');
      }
      await files.append(id, have, value);
      have += value.length;
      if (Date.now() - saved >= SAVE_EVERY_MS) {
        saved = Date.now();
        patch(id, { downloaded: have });
      }
    }
    if (have !== total) return problem(id, 'unreachable');
    patch(id, { state: 'downloaded', downloaded: total, path: files.finish(id) });
  } catch {
    if (!stop.signal.aborted) problem(id, 'unreachable');
  } finally {
    clearTimeout(stall);
    unwatch();
    // cancel removes itself from the map first; then there is nothing left to record
    if (running.get(id) === stop) {
      running.delete(id);
      stop.abort();
      const now = find(id);
      if (now?.state === 'downloading' || now?.state === 'paused') {
        let kept = 0;
        try {
          kept = files.partSize(id);
        } catch {
          // unreadable: offer a fresh download
        }
        patch(id, { state: kept ? 'paused' : 'unit', downloaded: kept });
      }
    }
  }
}

export function pauseDownload(id: string): void {
  running.get(id)?.abort();
}

/** Stops and forgets what was downloaded. */
export function cancelDownload(id: string, files: ClipFiles = clipFiles): void {
  running.get(id)?.abort();
  running.delete(id);
  removePartial(id, files);
  problem(id, undefined);
  patch(id, { state: 'unit', downloaded: 0, path: null });
}

/** Removes the copy on the phone. False while an active SOS needs it. */
export function deleteDownload(id: string, files: ClipFiles = clipFiles): boolean {
  const keep = sosProtected();
  if (!keep || keep.clips.has(id)) return false;
  cancelDownload(id, files);
  return true;
}

/** Asks the unit again only while it is still preparing one of these clips. */
export function usePollPending(clips: (Clip | undefined)[]): void {
  const pending = clips.some((c) => c && stateOf(c) === 'pending');
  useEffect(() => {
    if (!pending) return;
    const timer = setInterval(() => void syncClips(), PENDING_POLL_MS);
    return () => clearInterval(timer);
  }, [pending]);
}
