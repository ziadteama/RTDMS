import { useLive } from '@/state/live';

import { triggerSos } from './emergency';
import { active, snapshots } from './sos-controller';

const RETRY_MS = 5_000;

/** The Pi's `alert.emergency` starts the SOS: "unresponsive" (driver not responding) or "crash"
 * (a collision reported by the vehicle). Missing/offline data does not end an episode; only a
 * subsequent clear alert does. */
export function startUnresponsiveMonitor(): () => void {
  let episode = false;
  let retryAt = 0;
  const check = () => {
    const { alert, connection } = useLive.getState();
    if (connection !== 'online' || !alert) return;
    if (!alert.emergency) { episode = false; retryAt = 0; return; }
    if (episode || Date.now() < retryAt) return;
    try {
      if (snapshots().some(active)) { episode = true; return; }
    } catch { /* A failed read must not prevent native start from retaining the trigger. */ }
    retryAt = Date.now() + RETRY_MS;
    episode = triggerSos(alert.emergency === 'crash' ? 'crash' : 'unresponsive') !== -1;
  };
  const unsubscribe = useLive.subscribe(check);
  check();
  return unsubscribe;
}
