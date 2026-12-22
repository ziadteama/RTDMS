import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useEffectEvent, useState } from 'react';

import { active, snapshots, watchSos } from '@/services/sos-controller';

/** The SOS these screens are about: an active one first, then the one asked for, then the latest. */
export function useSos() {
  const { incident } = useLocalSearchParams<{ incident?: string }>();
  const read = () => {
    try {
      const rows = snapshots();
      return rows.find(active) ?? rows.find((s) => s.id === Number(incident)) ?? rows[rows.length - 1];
    } catch {
      return undefined; // observeEmergencies reports unavailable protection
    }
  };
  const [row, setRow] = useState(read);
  const refresh = useEffectEvent(() => setRow(read()));
  const ticking = row?.stage === 'COUNTDOWN' && !row.decision;
  useEffect(() => {
    const first = setTimeout(refresh, 0);
    const stop = watchSos(refresh);
    const timer = ticking ? setInterval(refresh, 250) : undefined;
    return () => { clearTimeout(first); clearInterval(timer); stop(); };
  }, [incident, ticking]);
  return row;
}

/** Opened from a notification after a cold start there is no screen to go back to. */
export const leave = () => (router.canGoBack() ? router.back() : router.replace('/'));
/** "Done" and "Back to Drive" go to Drive, not one screen back. */
export const toDrive = () => router.dismissTo('/');
