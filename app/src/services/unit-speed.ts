/**
 * The speed the phone may tell the unit. The unit can go quiet for a parked car, so "slow" must be
 * certain: expo-location on Android reports 0 when the phone has no speed at all (a tunnel), and a
 * wrong 0 would silence a real warning. A speed counts only from a fresh, accurate fix, and a slow
 * one only when the position has stayed put as well. Anything doubtful is null: nothing is sent.
 */
export type SpeedFix = { at: number; lat: number; lon: number; accuracy: number | null; speed: number | null };

const MAX_AGE_MS = 3_000;
const MAX_ACCURACY_M = 25;
const SPAN_MS = 4_000; // compare with the position at least this long ago
const KEEP_MS = 8_000;

function metres(a: SpeedFix, b: SpeedFix): number {
  // Flat-earth distance: exact enough over a few seconds of driving.
  const x = (b.lon - a.lon) * Math.cos((a.lat * Math.PI) / 180);
  return Math.hypot(x, b.lat - a.lat) * 111_195;
}

export class UnitSpeed {
  private fixes: SpeedFix[] = [];

  /** km/h to send, or null when the speed is not certain. */
  next(fix: SpeedFix, now: number): number | null {
    if (fix.accuracy === null || fix.accuracy > MAX_ACCURACY_M || now - fix.at > MAX_AGE_MS) {
      this.fixes = [];
      return null;
    }
    this.fixes = this.fixes.filter((f) => f.at < fix.at && f.at >= fix.at - KEEP_MS);
    const old = this.fixes.filter((f) => f.at <= fix.at - SPAN_MS).at(-1);
    this.fixes.push(fix);
    const gps = fix.speed !== null && fix.speed >= 0 ? fix.speed * 3.6 : 0;
    if (!old) return gps > 0 ? round(gps) : null;
    return round(Math.max(gps, (metres(old, fix) / (fix.at - old.at)) * 3_600));
  }
}

const round = (kmh: number) => Math.min(400, Math.round(kmh * 10) / 10);
