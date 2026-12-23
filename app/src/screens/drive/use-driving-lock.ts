import { gpsLost } from '@/crash/arm-state';
import { currentTripId } from '@/services/trips';
import { useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

/** Lock above ~10 km/h, unlock below 7 km/h (hysteresis so it does not flicker at 10). FR-DRV-3. */
export const LOCK_KMH = 10;
const UNLOCK_KMH = 7;
/** With no speed, the lock is held until the drive is over: no unit, no trip, for this long. */
export const UNKNOWN_UNLOCK_MS = 60_000;

let locked = false;
let unknownSince: number | null = null;

/** One lock for the whole app, so navigation and the Drive screen cannot disagree. */
export function nextLock(speed: number | null, driveOver: boolean, now: number): boolean {
  if (speed !== null) {
    unknownSince = null;
    locked = locked ? speed >= UNLOCK_KMH : speed > LOCK_KMH;
  } else {
    unknownSince ??= now;
    if (driveOver && now - unknownSince >= UNKNOWN_UNLOCK_MS) locked = false;
  }
  return locked;
}

export function resetDrivingLock() {
  locked = false;
  unknownSince = null;
}

/** The lock as it stands, for code outside React. */
export const drivingNow = () => locked && !useSettings.getState().paused;

export function useDrivingLock(): boolean {
  const paused = useSettings((s) => s.paused);
  const moving = useLive((s) => {
    const now = Date.now();
    return nextLock(gpsLost(s.gpsAt, now) ? null : s.speedKmh, s.connection !== 'online' && currentTripId() === null, now);
  });
  return moving && !paused;
}
