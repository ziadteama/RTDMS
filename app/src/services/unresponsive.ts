import { db } from '@/state/db';
import { useLive } from '@/state/live';

import { triggerSos } from './emergency';

/** Longest countdown, messages and call window together. Older "pending" means the app was closed mid-SOS. */
const SOS_RUN_MS = 3 * 60_000;

/** Any SOS (crash, manual or unresponsive) counting down or being sent. */
export const sosRunning = (now = Date.now()): boolean =>
  db.incidents().some((i) => i.outcome === 'pending' && now - i.t < SOS_RUN_MS);

/** The Pi's `alert.emergency` starts the SOS: "unresponsive" (driver not responding) or "crash"
 * (a collision reported by the vehicle). Missing/offline data does not end an episode; only a
 * subsequent clear alert does. */
export function startUnresponsiveMonitor(): () => void {
  let episode = false;
  const check = () => {
    const { alert, connection } = useLive.getState();
    if (connection !== 'online' || !alert) return;
    if (!alert.emergency) { episode = false; return; }
    if (episode) return;
    episode = true;
    // An SOS already running covers this one.
    if (!sosRunning()) triggerSos(alert.emergency === 'crash' ? 'crash' : 'unresponsive');
  };
  const unsubscribe = useLive.subscribe(check);
  check();
  return unsubscribe;
}
