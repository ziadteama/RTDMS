/**
 * FR-ALT-4, pi-link 1.8: per-category sensitivity goes to the unit. The choice lives in settings,
 * so it is kept while the unit is away and sent again on every reconnect. `saved` only after the
 * unit sent the same values back.
 */
import { setLive, useLive } from '@/state/live';
import { useSettings, type AlertCategory } from '@/state/settings';

import { pi } from './pi';

export const RETRY_MS = 30_000;

const wanted = () => {
  const a = useSettings.getState().alerts;
  return {
    drowsiness: a.drowsiness.sensitivity, distraction: a.distraction.sensitivity,
    phone: a.phone.sensitivity, drinking: a.drinking.sensitivity,
  };
};

const field = (v: unknown, key: string): unknown =>
  typeof v === 'object' && v !== null ? (v as Record<string, unknown>)[key] : undefined;

export function startSensitivitySync(): () => void {
  let alive = true;
  let run = 0;
  let retry: ReturnType<typeof setTimeout> | null = null;

  const sync = async () => {
    const mine = ++run;
    if (retry) clearTimeout(retry);
    retry = null;
    setLive({ sensitivitySync: 'waiting' });
    if (useSettings.getState().demo || useLive.getState().connection !== 'online') return;
    const want = wanted();
    const stale = () => !alive || mine !== run;
    try {
      const capabilities = field(await pi().get('/health', 3000), 'capabilities');
      if (stale()) return;
      if (!Array.isArray(capabilities) || !capabilities.includes('category_sensitivity')) {
        setLive({ sensitivitySync: 'unsupported' });
        return;
      }
      const got = field(await pi().send('PUT', '/settings', { category_sensitivity: want }), 'category_sensitivity');
      if (stale()) return;
      if (!(Object.keys(want) as AlertCategory[]).every((k) => field(got, k) === want[k])) throw new Error('not confirmed');
      setLive({ sensitivitySync: 'saved' });
    } catch {
      if (stale()) return;
      setLive({ sensitivitySync: 'failed' });
      retry = setTimeout(() => void sync(), RETRY_MS);
    }
  };

  const offLive = useLive.subscribe((s, prev) => {
    if (s.connection !== prev.connection) void sync();
  });
  const offSettings = useSettings.subscribe((s, prev) => {
    if (s.alerts !== prev.alerts) void sync();
  });
  void sync();
  return () => {
    alive = false;
    if (retry) clearTimeout(retry);
    offLive();
    offSettings();
  };
}
