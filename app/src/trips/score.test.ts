import { deductionFor, judgeable, rollingScore, scoreOf, weekStart, weeklyTrend } from './score';

const ev = (id: number, kind: string, value: string, detail: string | null = 'face drowsy') => ({ id, t: id, kind, value, detail });
const day = 86400_000;

describe('score v2', () => {
  const deductions = [ev(1, 'alert', 'short_beep', 'face distracted'), ev(2, 'alert', 'repeated')].map((e) => deductionFor(e)!);

  it('starts at 100 and takes the documented points, each with reason, time and source', () => {
    expect(scoreOf(deductions, [])).toBe(91);
    expect(deductions[0]).toMatchObject({ reason: 'away', points: 3, t: 1, source: 'unit' });
  });

  it('a disputed alert gives its points back, and only its own', () => {
    expect(scoreOf(deductions, [{ id: 2, disputed: true }])).toBe(97);
    expect(scoreOf(deductions, [{ id: 1, disputed: true }])).toBe(94);
    expect(scoreOf(deductions, [{ id: 2, disputed: false }])).toBe(91);
  });

  it('never takes points for what the phone notices, braking included', () => {
    for (const kind of ['crash', 'sos', 'unresponsive', 'braking', 'disconnected', 'state']) expect(deductionFor(ev(3, kind, '7'))).toBeNull();
  });

  it('does not go below zero', () => {
    expect(scoreOf(Array.from({ length: 20 }, (_, i) => deductionFor(ev(i, 'alert', 'max'))!), [])).toBe(0);
  });

  it('does not judge a short drive or one that was mostly not watched', () => {
    expect(judgeable(299, 299)).toBe(false);
    expect(judgeable(600, 700)).toBe(true);
    expect(judgeable(600, 3600)).toBe(false);
  });
});

describe('trends', () => {
  const now = new Date(2026, 10, 20, 12).getTime(); // Friday
  const trip = (daysAgo: number, score: number | null, role: 'driver' | 'passenger' = 'driver') => ({ startedAt: now - daysAgo * day, score, role });

  it('rolling 14 days needs three scored driver trips and ignores the rest', () => {
    const two = [trip(1, 90), trip(2, 80), trip(3, null), trip(4, 10, 'passenger'), trip(20, 10)];
    expect(rollingScore(two, now)).toBeNull();
    expect(rollingScore([...two, trip(5, 100)], now)).toBe(90);
  });

  it('averages scored driver trips per week, oldest first', () => {
    const thisWeek = weekStart(now);
    const at = (t: number, score: number | null, role: 'driver' | 'passenger' = 'driver') => ({ startedAt: t, score, role });
    const trend = weeklyTrend(
      [at(thisWeek + 1, 80), at(thisWeek + 2, 90), at(thisWeek + 3, 0, 'passenger'), at(thisWeek - 7 * day + 1, 60), at(thisWeek - 7 * day + 2, null)],
      now,
      3,
    );
    expect(trend.map((w) => w.score)).toEqual([null, 60, 85]);
    expect(trend[2]!.trips).toBe(2);
    expect(new Date(trend[2]!.week).getDay()).toBe(1); // Monday
  });
});
