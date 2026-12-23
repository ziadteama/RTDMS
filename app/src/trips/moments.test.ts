import { EMPTY_SUMMARY, type Trip, type TripEvent } from './model';
import { moments, tripSay, usualRange, weekSay } from './moments';

const trip: Trip = { id: 1, startedAt: 0, endedAt: 1000, demo: false, score: 80, summary: EMPTY_SUMMARY };
const ev = (id: number, t: number, kind: TripEvent['kind'], value: string, detail: string | null = null): TripEvent => ({ id, tripId: 1, t, kind, value, detail });
const alert = (t: number, value: string, detail: string | null) => ev(t, t, 'alert', value, detail);
const say = (events: TripEvent[], over: Partial<Trip> = {}, gaps = false) => tripSay({ ...trip, ...over }, moments(events, 0, 1000), gaps);

test('moments keep alerts and emergencies, in time order, placed along the drive', () => {
  const ms = moments(
    [alert(900, 'repeated', 'face drowsy'), ev(1, 0, 'connected', ''), alert(250, 'continuous', 'phone sustained'), ev(2, 950, 'crash', '7', '6.5'), ev(3, 260, 'state', 'phone')],
    0, 1000,
  );
  expect(ms.map((m) => [m.pose, m.pattern, m.at])).toEqual([['phone', 'continuous', 0.25], ['drowsy', 'repeated', 0.9], ['other', 'max', 0.95]]);
});

test('an unknown or missing reason is never called drowsy, phone or looking away', () => {
  expect(moments([alert(10, 'repeated', null), alert(20, 'max', 'test alert')], 0, 1000).map((m) => m.pose)).toEqual(['other', 'other']);
});

test('the sentence names the most serious alert and does not overclaim', () => {
  expect(say([alert(100, 'short_beep', 'face distracted'), alert(900, 'repeated', 'face drowsy')])).toEqual({ key: 'say.drowsyEnd' });
  expect(say([alert(100, 'repeated', 'face drowsy'), alert(900, 'repeated', 'face drowsy')])).toEqual({ key: 'say.drowsy', n: 2 });
  expect(say([alert(100, 'short_beep', 'face distracted')])).toEqual({ key: 'say.awayOne', n: 1 });
  expect(say([])).toEqual({ key: 'say.steady' });
  expect(say([], {}, true)).toEqual({ key: 'say.none' });
  expect(say([], { score: null })).toEqual({ key: 'say.short' });
  expect(say([ev(1, 5, 'sos', '1', '')], { score: null })).toEqual({ key: 'moment.sos' });
  expect(say([], { endedAt: null })).toEqual({ key: 'trips.inProgress' });
  expect(say([ev(1, 5, 'crash', '1', '7'), alert(6, 'max', 'face drowsy')])).toEqual({ key: 'moment.crash' });
});

test('usual range needs two earlier scored weeks', () => {
  const w = (...s: (number | null)[]) => s.map((score) => ({ score }));
  expect(usualRange(w(null, 80, 90))).toBeNull();
  expect(usualRange(w(86, null, 96, 84))).toEqual({ lo: 86, hi: 96 });
  expect([w(86, 96, 84), w(86, 96, 97), w(86, 96, 90), w(86, 96, null), w(null, null), w(null, 90)].map(weekSay)).toEqual([
    'week.below', 'week.above', 'week.usual', 'week.none', 'week.empty', 'week.early',
  ]);
});
