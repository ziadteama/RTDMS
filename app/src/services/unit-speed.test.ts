import { UnitSpeed, type SpeedFix } from './unit-speed';

const T0 = 1_800_000_000_000;
const fix = (s: number, over: Partial<SpeedFix> = {}): SpeedFix =>
  ({ at: T0 + s * 1000, lat: 30, lon: 31, accuracy: 5, speed: 0, ...over });
const run = (fixes: SpeedFix[], u = new UnitSpeed()) => fixes.map((f) => u.next(f, f.at));

test('a standing car reads 0 only after its position has held for 4 s', () => {
  expect(run([0, 1, 2, 3, 4, 5].map((s) => fix(s)))).toEqual([null, null, null, null, 0, 0]);
});

test('a moving car reports the GPS speed at once', () => {
  expect(run([fix(0, { speed: 15 })])).toEqual([54]);
});

test('0 from a phone with no speed reading is overruled by the moving position', () => {
  // 20 m north per second = 72 km/h, while the phone claims 0
  const out = run([0, 1, 2, 3, 4, 5].map((s) => fix(s, { lat: 30 + (s * 20) / 111_195 })));
  expect(out.slice(0, 4)).toEqual([null, null, null, null]);
  expect(out[4]).toBeCloseTo(72, 0);
  expect(out[5]).toBeCloseTo(72, 0);
});

test('an inaccurate or old fix sends nothing and starts the check again', () => {
  const u = new UnitSpeed();
  run([0, 1, 2, 3, 4].map((s) => fix(s)), u);
  expect(u.next(fix(5, { accuracy: 80 }), T0 + 5000)).toBeNull();
  expect(u.next(fix(6), T0 + 6000)).toBeNull();
  expect(u.next(fix(7, { accuracy: null }), T0 + 7000)).toBeNull();
  expect(u.next(fix(8, { speed: 10 }), T0 + 12_000)).toBeNull();
});
