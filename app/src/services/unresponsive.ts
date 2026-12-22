import { db } from '@/state/db';
import { useLive } from '@/state/live';

import { triggerSos } from './emergency';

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
    // Any SOS already counting down (crash, manual or unresponsive) covers this one.
    const running = db.incidents().some((i) => i.outcome === 'pending');
    if (!running) triggerSos(alert.emergency === 'crash' ? 'crash' : 'unresponsive');
  };
  const unsubscribe = useLive.subscribe(check);
  check();
  return unsubscribe;
}
