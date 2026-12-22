import { buildAllClearSms, buildSosSms } from './sos-message';

// C6, AC-SOS-6. SosEngineTest.kt checks the same strings.
const at = Date.UTC(2026, 11, 22, 15, 34);
const fix = { lat: 30.4659, lon: 31.1848, at };
let zone: jest.SpyInstance[] = [];

beforeEach(() => {
  // Cairo, whatever machine runs the test.
  zone = [
    jest.spyOn(Date.prototype, 'getTimezoneOffset').mockReturnValue(-120),
    jest.spyOn(Date.prototype, 'getHours').mockImplementation(function (this: Date) { return (this.getUTCHours() + 2) % 24; }),
    jest.spyOn(Date.prototype, 'getMinutes').mockImplementation(function (this: Date) { return this.getUTCMinutes(); }),
    jest.spyOn(Date.prototype, 'getDate').mockImplementation(function (this: Date) { return this.getUTCDate(); }),
    jest.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions')
      .mockReturnValue({ timeZone: 'Africa/Cairo' } as Intl.ResolvedDateTimeFormatOptions),
  ];
});
afterEach(() => zone.forEach((spy) => spy.mockRestore()));

test('the SOS texts are the approved ones', () => {
  expect(buildSosSms({ kind: 'crash', name: 'Ahmed', trigger: at, now: at + 30_000, fix })).toBe(
    'Sahi SOS: Ahmed may have crashed. Location 30.46590,31.18480 at 17:34 EET, 22 Dec 2026. Please call now.');
  expect(buildSosSms({ kind: 'crash', name: 'Ahmed', trigger: at, now: at + 30_000, fix: { ...fix, at: at - 300_000 } })).toBe(
    'Sahi SOS: Ahmed may have crashed at 17:34 EET, 22 Dec 2026. Last location 30.46590,31.18480 at 17:29 EET (5 min old). Please call now.');
  expect(buildSosSms({ kind: 'manual', name: 'Ahmed', trigger: at, now: at })).toBe(
    'Sahi SOS: Ahmed asked for help at 17:34 EET, 22 Dec 2026. Location unknown. Please call now.');
  expect(buildSosSms({ kind: 'unresponsive', trigger: at, now: at })).toContain('The driver is not responding');
});

test('a fix is stale after two minutes, or when its time is in the future', () => {
  const text = (offset: number) => buildSosSms({ kind: 'crash', trigger: at, now: at, fix: { ...fix, at: at + offset } });
  expect(text(-120_000)).not.toContain('Last location');
  expect(text(-120_001)).toContain('(2 min old)');
  expect(text(1)).toContain('(age unknown)');
  expect(buildSosSms({ kind: 'crash', trigger: at, now: at, fix: { lat: 91, lon: 0, at } })).toContain('Location unknown.');
});

test('the all clear repeats the time and the SOS location', () => {
  expect(buildAllClearSms({ name: 'Ahmed', now: at + 240_000, trigger: at, fix })).toBe(
    'Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS location was 30.46590,31.18480 at 17:34 EET.');
  expect(buildAllClearSms({ name: 'Ahmed', now: at + 240_000, trigger: at })).toBe(
    'Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS at 17:34 EET, location unknown.');
});

test('every text is one GSM-7 message with the longest or oddest names', () => {
  const worst = { lat: -89.999999, lon: -179.999999, at: at - 1e11 };
  for (const name of ['A'.repeat(60), '[{|}]~^'.repeat(9), 'أحمد'.repeat(15), 'José '.repeat(12)]) {
    for (const text of [
      buildSosSms({ kind: 'unresponsive', name, trigger: at, now: at, fix: worst }),
      buildSosSms({ kind: 'crash', name, trigger: at, now: at }),
      buildAllClearSms({ name, now: at, trigger: at, fix: worst }),
      buildAllClearSms({ name, now: at, trigger: at }),
    ]) {
      expect(text.length).toBeLessThanOrEqual(160);
      expect(text).toMatch(/^[ -Z_a-z]+$/);
    }
  }
});
