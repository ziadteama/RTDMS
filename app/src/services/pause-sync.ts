/**
 * FR-DRV-5, pi-link 1.9: a pause also silences the unit. The unit forgets it on a restart, or ten
 * minutes after this phone's session ends, so the choice is sent again on every reconnect and when
 * the app comes back to the front. `confirmed` only after the unit sent the same value back.
 */
import { AppState } from 'react-native';

import { getBleLink } from '@/pi/ble';
import { setLive, useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { pi } from './pi';

export const PAUSE_RETRY_MS = 5000;

const field = (v: unknown, key: string): unknown =>
  typeof v === 'object' && v !== null ? (v as Record<string, unknown>)[key] : undefined;

export function startPauseSync(): () => void {
  const link = getBleLink();
  let alive = true;
  let run = 0;
  let retry: ReturnType<typeof setTimeout> | null = null;

  const sync = async () => {
    const mine = ++run;
    if (retry) clearTimeout(retry);
    retry = null;
    setLive({ unitPause: 'waiting' });
    if (useSettings.getState().demo || link.state !== 'online') return;
    const paused = useSettings.getState().paused;
    const stale = () => !alive || mine !== run;
    try {
      const capabilities = field(await pi().get('/health', 3000), 'capabilities');
      if (stale()) return;
      if (!Array.isArray(capabilities) || !capabilities.includes('paused')) {
        setLive({ unitPause: 'unsupported' });
        return;
      }
      const got = field(await pi().send('PUT', '/settings', { paused }), 'paused');
      if (stale()) return;
      if (got !== paused) throw new Error('not confirmed');
      setLive({ unitPause: 'confirmed' });
    } catch {
      if (!stale()) retry = setTimeout(() => void sync(), PAUSE_RETRY_MS);
    }
  };

  const offLink = link.onState(() => void sync());
  const offSettings = useSettings.subscribe((s, prev) => {
    if (s.paused !== prev.paused || s.demo !== prev.demo) void sync();
  });
  const app = AppState.addEventListener('change', (state) => { if (state === 'active') void sync(); });
  void sync();
  return () => {
    alive = false;
    if (retry) clearTimeout(retry);
    offLink();
    offSettings();
    app.remove();
  };
}

/** Paused here, but a paired unit has not confirmed it: it may still sound alerts. */
export function useUnitMayAlert(): boolean {
  const confirmed = useLive((s) => s.unitPause === 'confirmed');
  return useSettings((s) => s.paused && !s.demo && !!s.bleName) && !confirmed;
}
