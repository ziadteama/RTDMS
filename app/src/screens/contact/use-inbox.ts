/** Keeps an emergency screen current while it is on show, and drops what expires. */
import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect } from 'react';
import { AppState } from 'react-native';

import { useContactDemo } from '@/demo/contact';
import { useNow } from '@/hooks/use-now';
import { enablePush, purgeExpired, useContact } from '@/services/contact-role';
import type { ContactRequest } from '@/services/relay/contact-role';

export const REFRESH_MS = 15_000;

export function useInbox(refresh: () => Promise<void>) {
  const demo = useContactDemo();
  const requests = useContact((s) => s.requests);
  const inbox = useContact((s) => s.inbox);
  const now = useNow(10_000);
  useFocusEffect(useCallback(() => {
    if (demo) return;
    const run = () => { void refresh().catch(() => {}); };
    run();
    void enablePush();
    const timer = setInterval(run, REFRESH_MS);
    const sub = AppState.addEventListener('change', (state) => { if (state === 'active') run(); });
    return () => { clearInterval(timer); sub.remove(); };
  }, [demo, refresh]));
  useEffect(() => purgeExpired(), [now]);
  // Never render coordinates past their limit, even before the cache is purged.
  const list: ContactRequest[] = (demo ?? requests).map((r) => (r.locationExpiresAt <= now ? { ...r, location: null } : r));
  return { demo: !!demo, inbox: demo ? 'ready' as const : inbox, requests: list, now };
}
