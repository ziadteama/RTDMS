import { act, renderHook } from '@testing-library/react-native';

import { db } from '@/state/db';
import type { Clip } from '@/state/db-api';
import { INITIAL_LIVE, useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { cancelDownload, deleteDownload, downloadClip, pauseDownload, reconcileClips, syncClips, useClipProblems, usedMB, usePollPending } from './clips';
import { incidentBases } from '@/pi/transport';
import type { ClipFiles } from './clips-files';
import { clearSos, startSos } from './sos-controller';

jest.mock('@/state/db', () => jest.requireActual('@/state/db.web'));
jest.mock('@modules/sahi-native', () => ({ __esModule: true, default: null }));
jest.mock('expo-sqlite/kv-store', () => ({ Storage: { getItemSync: () => null, setItemSync: jest.fn(), removeItemSync: jest.fn() } }));
jest.mock('@/state/secure', () => {
  const state = { piToken: 'owner-secret' as string | null };
  return { useSecure: { getState: () => state, setState: (p: object) => Object.assign(state, p) } };
});

function fakeFiles(free = 1e12) {
  const part = new Map<string, number[]>();
  const done = new Map<string, number[]>();
  const tags = new Map<string, string>();
  const files: ClipFiles = {
    partSize: (id) => part.get(id)?.length ?? 0,
    doneSize: (id) => done.get(id)?.length ?? null,
    doneUri: (id) => `file:///${id}.mp4`,
    etag: (id) => tags.get(id) || null,
    restart: (id, etag) => { part.set(id, []); tags.set(id, etag ?? ''); },
    append: async (id, at, bytes) => { part.get(id)!.splice(at, bytes.length, ...bytes); },
    finish: (id) => { done.set(id, part.get(id)!); part.delete(id); return `file:///${id}.mp4`; },
    remove: (id) => { part.delete(id); done.delete(id); tags.delete(id); },
    freeSpace: () => free,
  };
  return { files, part, done, tags };
}

const DATA = [1, 2, 3, 4, 5, 6, 7, 8];
/** A response that hands out `chunks`, then ends; `hang` leaves it open until aborted. */
function reply(status: number, headers: Record<string, string>, chunks: number[][] = [], hang = false) {
  return (init: RequestInit) => ({
    status,
    ok: status < 300,
    headers: new Headers(headers),
    body: {
      getReader: () => {
        let i = 0;
        return {
          read: () => i < chunks.length
            ? Promise.resolve({ done: false, value: new Uint8Array(chunks[i++]!) })
            : hang
              ? new Promise((_, fail) => init.signal!.addEventListener('abort', () => fail(new Error('aborted'))))
              : Promise.resolve({ done: true }),
        };
      },
    },
  });
}
function server(...replies: ReturnType<typeof reply>[]) {
  const calls: { url: string; headers: Record<string, string> }[] = [];
  const get = jest.fn(async (url: string, init: RequestInit) => {
    calls.push({ url, headers: init.headers as Record<string, string> });
    return replies.shift()!(init);
  });
  return { get: get as unknown as typeof fetch, calls };
}
const full = reply(200, { etag: '"v1"', 'content-length': '8' }, [[1, 2, 3, 4], [5, 6, 7, 8]]);
const clip = (over: Partial<Clip> = {}): Clip => ({
  incidentId: 'a', tripId: null, kind: 'crash', eventTime: 1, size: 8, downloaded: 0, path: null, state: 'unit', expiresAt: null, ...over,
});
const row = () => db.clips().find((c) => c.incidentId === 'a')!;
const problem = () => useClipProblems.getState().a;
const tick = () => new Promise((r) => setTimeout(r, 0));

beforeEach(() => {
  db.wipe();
  clearSos();
  useSettings.getState().reset();
  useLive.setState(INITIAL_LIVE);
  useSecure.setState({ piToken: 'owner-secret' });
  useClipProblems.setState({ a: undefined });
  db.saveClip(clip());
});

test('downloads with the owner secret from the incident port and is playable only when whole', async () => {
  const f = fakeFiles();
  const s = server(full);
  await downloadClip('a', { fetch: s.get, files: f.files });
  expect(s.calls[0]).toEqual({ url: 'http://10.42.0.1:8081/incidents/a/clip.mp4', headers: { Authorization: 'Bearer owner-secret' } });
  expect(row()).toMatchObject({ state: 'downloaded', downloaded: 8, path: 'file:///a.mp4' });
  expect(f.done.get('a')).toEqual(DATA);
});

test('pause keeps the part; resume asks for the rest with Range and If-Range', async () => {
  const f = fakeFiles();
  const s = server(reply(200, { etag: '"v1"', 'content-length': '8' }, [[1, 2, 3]], true), reply(206, { 'content-range': 'bytes 3-7/8' }, [[4, 5, 6, 7, 8]]));
  const first = downloadClip('a', { fetch: s.get, files: f.files });
  await tick();
  pauseDownload('a');
  await first;
  expect(row()).toMatchObject({ state: 'paused', downloaded: 3, path: null });
  expect(f.done.size).toBe(0);
  await downloadClip('a', { fetch: s.get, files: f.files });
  expect(s.calls[1]!.headers).toMatchObject({ Range: 'bytes=3-', 'If-Range': '"v1"' });
  expect(f.done.get('a')).toEqual(DATA);
});

test('a changed clip (200 to a range request) restarts instead of splicing two files', async () => {
  const f = fakeFiles();
  f.files.restart('a', '"old"');
  await f.files.append('a', 0, new Uint8Array([9, 9, 9]));
  await downloadClip('a', { fetch: server(full).get, files: f.files });
  expect(f.done.get('a')).toEqual(DATA);
});

test('416 starts over once; a wrong Content-Range is refused', async () => {
  const f = fakeFiles();
  f.files.restart('a', '"v1"');
  await f.files.append('a', 0, new Uint8Array([9, 9, 9]));
  const s = server(reply(416, { 'content-range': 'bytes */2' }), full);
  await downloadClip('a', { fetch: s.get, files: f.files });
  expect(s.calls[1]!.headers.Range).toBeUndefined();
  expect(f.done.get('a')).toEqual(DATA);

  db.saveClip(clip());
  f.files.remove('a');
  f.files.restart('a', '"v1"');
  await f.files.append('a', 0, new Uint8Array([1, 2]));
  await downloadClip('a', { fetch: server(reply(206, { 'content-range': 'bytes 0-7/8' }, [DATA])).get, files: f.files });
  expect(problem()).toBe('failed');
  expect(f.done.size).toBe(0);
});

test('a short body is never turned into a playable file', async () => {
  const f = fakeFiles();
  await downloadClip('a', { fetch: server(reply(200, { etag: '"v1"', 'content-length': '8' }, [[1, 2]])).get, files: f.files });
  expect(row()).toMatchObject({ state: 'paused', downloaded: 2, path: null });
  expect(f.done.size).toBe(0);
});

test('checks the storage limit and free space before asking', async () => {
  db.saveClip(clip({ incidentId: 'b', size: 99_999_999, state: 'downloaded', downloaded: 99_999_999 }));
  const s = server();
  await downloadClip('a', { fetch: s.get, files: fakeFiles().files });
  expect(problem()).toBe('full');
  db.deleteClip('b');
  await downloadClip('a', { fetch: s.get, files: fakeFiles(100).files });
  expect(problem()).toBe('space');
  expect(s.calls).toHaveLength(0);
  expect(row().state).toBe('unit');
});

test('no download while driving, and driving off stops one that is running', async () => {
  const f = fakeFiles();
  useLive.setState({ speedKmh: 40 });
  const s = server(reply(200, { etag: '"v1"', 'content-length': '8' }, [[1, 2]], true));
  await downloadClip('a', { fetch: s.get, files: f.files });
  expect(s.calls).toHaveLength(0);
  useLive.setState({ speedKmh: 0 });
  const running = downloadClip('a', { fetch: s.get, files: f.files });
  await tick();
  useLive.setState({ speedKmh: 30 });
  await running;
  expect(problem()).toBe('moving');
  expect(row()).toMatchObject({ state: 'paused', downloaded: 2 });
});

test('cancel forgets the part', async () => {
  const f = fakeFiles();
  const running = downloadClip('a', { fetch: server(reply(200, { etag: '"v1"', 'content-length': '8' }, [[1, 2]], true)).get, files: f.files });
  await tick();
  cancelDownload('a', f.files);
  await running;
  expect(f.part.size).toBe(0);
  expect(row()).toMatchObject({ state: 'unit', downloaded: 0 });
});

test('after the app is killed the download shows as paused at what is on disk', async () => {
  const f = fakeFiles();
  db.saveClip(clip({ state: 'downloading', downloaded: 6 }));
  f.files.restart('a', '"v1"');
  await f.files.append('a', 0, new Uint8Array([1, 2, 3]));
  reconcileClips(f.files);
  expect(row()).toMatchObject({ state: 'paused', downloaded: 3 });
  db.saveClip(clip({ state: 'downloaded', downloaded: 8, path: 'file:///a.mp4' }));
  reconcileClips(f.files); // the file is gone
  expect(row()).toMatchObject({ state: 'unit', path: null });
});

test('401 asks to pair again; 404 on a clip with no video is not a failed download', async () => {
  await downloadClip('a', { fetch: server(reply(401, {})).get, files: fakeFiles().files });
  expect(problem()).toBe('pair');
  useClipProblems.setState({ a: undefined });
  const list = [{ id: 'a', t_crash: 1, g_peak: 5, clip_ready: false }];
  const get = jest.fn(async (url: string) => url.endsWith('clip.mp4')
    ? { status: 404, headers: new Headers() }
    : { status: 200, ok: true, json: async () => list });
  await downloadClip('a', { fetch: get as unknown as typeof fetch, files: fakeFiles().files });
  expect(row().state).toBe('unknown');
  expect(problem()).toBeUndefined();
});

test('sync reads size and expiry, marks what the unit dropped, and keeps phone copies', async () => {
  db.saveClip(clip({ incidentId: 'gone' }));
  db.saveClip(clip({ incidentId: 'kept', state: 'downloaded', downloaded: 8, path: 'file:///k.mp4' }));
  const list = [
    { id: 'a', t_crash: 5, g_peak: 5, clip_ready: true, size_bytes: 4194304, expires_at_ms: 9_000 },
    { id: 'old', t_crash: 5, g_peak: 5, clip_ready: true, size_bytes: 1, expires_at_ms: 10 },
    { id: 'novideo', t_crash: 6, g_peak: 5, clip_ready: false },
  ];
  const get = jest.fn(async () => ({ status: 200, ok: true, json: async () => list }));
  expect(await syncClips(100, get as unknown as typeof fetch)).toBe('ok');
  const by = Object.fromEntries(db.clips().map((c) => [c.incidentId, c]));
  expect(by.a).toMatchObject({ size: 4194304, expiresAt: 9000, state: 'unit' });
  expect([by.old!.state, by.novideo!.state, by.gone!.state, by.kept!.state]).toEqual(['expired', 'unknown', 'expired', 'downloaded']);
  const dead = jest.fn().mockRejectedValue(new Error('no route'));
  expect(await syncClips(100, dead as unknown as typeof fetch)).toBe('unreachable');
  expect(dead).toHaveBeenCalledTimes(2); // 8081, then the configured address
  expect(await syncClips(100, (async () => ({ status: 401 })) as unknown as typeof fetch)).toBe('pair');
  expect(incidentBases('http://10.0.2.2:9000')).toEqual(['http://10.0.2.2:9000']);
});

test('a copy linked to a running SOS cannot be deleted', () => {
  db.saveClip(clip({ state: 'downloaded', downloaded: 8 }));
  const id = db.addIncident({ tripId: null, t: 1, kind: 'crash', gPeak: 5, lat: null, lon: null, piId: 'a', outcome: 'sent', checks: null, motion: [], clipPath: null, smsSent: 0, called: null });
  startSos({ kind: 'manual', id, uuid: 'u', seconds: 30, fix: null, contacts: [] }, true);
  expect(deleteDownload('a', fakeFiles().files)).toBe(false);
  expect(row().state).toBe('downloaded');
  clearSos();
  expect(deleteDownload('a', fakeFiles().files)).toBe(true);
  expect(row().state).toBe('unit');
  expect(usedMB(db.clips())).toBe(0);
});

test('clip_state is taken as said; a pending or missing video is never downloaded', async () => {
  const list = ['pending', 'unavailable', 'ready'].map((clip_state) => ({ id: clip_state, t_crash: 5, g_peak: 5, clip_ready: clip_state === 'ready', clip_state }));
  await syncClips(100, (async () => ({ status: 200, ok: true, json: async () => list })) as unknown as typeof fetch);
  const state = (id: string) => db.clips().find((c) => c.incidentId === id)!.state;
  expect(['pending', 'unavailable', 'ready'].map(state)).toEqual(['pending', 'unavailable', 'unit']);
  const s = server();
  await downloadClip('pending', { fetch: s.get, files: fakeFiles().files });
  await downloadClip('unavailable', { fetch: s.get, files: fakeFiles().files });
  expect(s.calls).toHaveLength(0);
});

test('asks the unit again only while a clip is pending', async () => {
  jest.useFakeTimers();
  const get = jest.fn(async () => ({ status: 200, ok: true, json: async () => [{ id: 'a', t_crash: 1, g_peak: 5, clip_ready: true, clip_state: 'ready' }] }));
  global.fetch = get as unknown as typeof fetch;
  db.saveClip(clip({ state: 'pending' as Clip['state'] }));
  const { rerender } = await renderHook((c: Clip) => usePollPending([c]), { initialProps: row() });
  await act(async () => { await jest.advanceTimersByTimeAsync(3000); });
  expect(get).toHaveBeenCalledTimes(1);
  await rerender(row());
  await act(async () => { await jest.advanceTimersByTimeAsync(9000); });
  expect(get).toHaveBeenCalledTimes(1);
  jest.useRealTimers();
});

test('recovers a complete MP4 when the process dies between rename and the database commit', () => {
  const f = fakeFiles();
  db.saveClip(clip({ state: 'downloading', downloaded: 4 }));
  f.done.set('a', DATA);
  reconcileClips(f.files);
  expect(row()).toMatchObject({ state: 'downloaded', downloaded: DATA.length, path: 'file:///a.mp4' });
});
