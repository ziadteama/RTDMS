import { expect, test } from "vitest";
import { buildAllClearSms, buildSosSms } from "../src/service/sosMessage.ts";

// AC-SOS-6. Same fixed examples as app/src/services/sos-message.test.ts.
test("cloud SMS matches the phone examples and stays in one GSM-7 segment", () => {
  const trigger = Date.UTC(2026, 11, 22, 15, 34);
  const fix = { lat: 30.4659, lon: 31.1848, at: trigger };
  const name = "Ahmed";
  const alert = { kind: "crash" as const, name, trigger, now: trigger + 30000 };
  const clear = { name, now: trigger + 240000, trigger };
  expect(buildSosSms({ ...alert, fix })).toBe(
    "Sahi SOS: Ahmed may have crashed. Location 30.46590,31.18480 at 17:34 EET, 22 Dec 2026. Please call now.");
  expect(buildSosSms({ ...alert, fix: { ...fix, at: trigger - 300000 } })).toBe(
    "Sahi SOS: Ahmed may have crashed at 17:34 EET, 22 Dec 2026. Last location 30.46590,31.18480 at 17:29 EET (5 min old). Please call now.");
  expect(buildSosSms({ ...alert, kind: "manual" })).toBe(
    "Sahi SOS: Ahmed asked for help at 17:34 EET, 22 Dec 2026. Location unknown. Please call now.");
  expect(buildAllClearSms({ ...clear, fix })).toBe(
    "Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS location was 30.46590,31.18480 at 17:34 EET.");
  expect(buildAllClearSms(clear)).toBe(
    "Sahi: Ahmed is OK, sent at 17:38 EET, 22 Dec 2026. SOS at 17:34 EET, location unknown.");
  const worst = { lat: -89.999999, lon: -179.999999, at: trigger - 1e11 };
  for (const name of ["A".repeat(60), "[{|}]~^".repeat(9), "أحمد".repeat(15), "José ".repeat(12)]) {
    for (const text of [
      buildSosSms({ ...alert, kind: "unresponsive", name, fix: worst }),
      buildSosSms({ ...alert, name }), buildAllClearSms({ ...clear, name, fix: worst }),
      buildAllClearSms({ ...clear, name }),
    ]) {
      expect(text.length).toBeLessThanOrEqual(160);
      expect(text).toMatch(/^[ -Z_a-z]+$/);
    }
  }
});
