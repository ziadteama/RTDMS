import { statusAt } from '@/demo/scenario';

import { adaptStatus } from './ble/adapt';
import { ANNOUNCE_GAP_MS, initialNotice, monitoringProblem, stepNotice, type NoticeKind } from './notice';
import { parseStatus } from './parse';

/** A status as the unit sends it over Bluetooth. */
const wire = (patch: Record<string, unknown>) =>
  parseStatus(adaptStatus({ fps: 14, face: true, state: 'alert', closure_ms: 0, calibrated: true, calibration: 'ok', ...patch }));
const GONE = { face: false, state: 'unavailable', closure_ms: undefined };

test.each<[string, Record<string, unknown>, NoticeKind | null]>([
  ['all is well', {}, null],
  ['no pictures', { ...GONE, fps: 0 }, 'camera'],
  ['lens covered', { ...GONE, camera_covered: true }, 'covered'],
  ['nobody visible', GONE, 'face'],
  ['implausible eye reading', { state: 'unavailable' }, 'setup'],
  ['head turned too far', { closure_ms: undefined }, 'eyes'],
  ['calibrating', { ...GONE, calibration: 'calibrating' }, null],
  ['starting', { ...GONE, state: 'starting' }, null],
])('problem: %s', (_, patch, kind) => {
  expect(monitoringProblem(wire(patch), true, true)).toBe(kind);
});

test('a lost link counts only if the unit was there before', () => {
  expect(monitoringProblem(null, false, false)).toBeNull();
  expect(monitoringProblem(wire({}), false, true)).toBe('unit');
  expect(monitoringProblem(null, true, true)).toBeNull();
});

test('the same fields arrive over HTTP; a unit without drowsiness has no eye problem', () => {
  const http = statusAt(5);
  expect(monitoringProblem(parseStatus(http), true, true)).toBeNull();
  expect(monitoringProblem(parseStatus({ ...http, face: false, camera_covered: true }), true, true)).toBe('covered');
  expect(monitoringProblem(parseStatus({ ...http, drowsiness: { ...http.drowsiness, closure_ms: null } }), true, true)).toBe('eyes');
  expect(monitoringProblem(parseStatus({ ...http, drowsiness: undefined }), true, true)).toBeNull();
});

/** Runs [time in ms, problem] steps and returns what was shown and announced at each. */
function run(steps: [number, NoticeKind | null][], may: (now: number) => boolean = () => true) {
  let state = initialNotice;
  return steps.map(([now, problem]) => {
    const r = stepNotice(state, problem, now, () => may(now));
    state = r.state;
    return [state.kind, r.announce];
  });
}

test('shows after 8 s without a break and clears after 2 s without a problem', () => {
  expect(run([[0, 'face'], [7999, 'face'], [8000, 'face'], [9000, null], [10_999, null], [11_000, null]]))
    .toEqual([[null, false], [null, false], ['face', true], ['face', false], ['face', false], [null, false]]);
  expect(run([[0, 'face'], [7000, null], [7100, 'face'], [15_000, 'face'], [15_100, 'face']]).map((r) => r[0]))
    .toEqual([null, null, null, null, 'face']);
});

test('a short gap keeps the notice up, and a new kind changes it without a second announcement', () => {
  expect(run([[0, 'face'], [8000, 'face'], [9000, null], [10_000, 'covered'], [10_500, null], [12_000, 'camera']]))
    .toEqual([[null, false], ['face', true], ['face', false], ['covered', false], ['covered', false], ['camera', false]]);
});

test('waits until it may speak, and speaks once', () => {
  expect(run([[0, 'covered'], [8000, 'covered'], [60_000, 'covered'], [61_000, 'covered']], (now) => now >= 60_000).map((r) => r[1]))
    .toEqual([false, false, true, false]);
});

test('at most one announcement in 5 minutes; a problem that is still there then is announced', () => {
  const second = 20_000;
  expect(run([[0, 'eyes'], [8000, 'eyes'], [10_000, null], [12_000, null], [second, 'eyes'], [second + 8000, 'eyes'],
    [8000 + ANNOUNCE_GAP_MS - 1, 'eyes'], [8000 + ANNOUNCE_GAP_MS, 'eyes']]))
    .toEqual([[null, false], ['eyes', true], ['eyes', false], [null, false], [null, false], ['eyes', false], ['eyes', false], ['eyes', true]]);
});
