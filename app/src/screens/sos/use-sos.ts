import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useEffectEvent, useState, useSyncExternalStore } from 'react';

import { AppState } from 'react-native';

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

function subscribeSos(refresh: () => void) {
  const stop = watchSos(refresh);
  const sub = AppState.addEventListener('change', refresh);
  return () => { stop(); sub.remove(); };
}

function hasEmergency() {
  try { return snapshots().some(active); }
  catch { return false; } // observeEmergencies reports unavailable protection.
}

export function useEmergency() {
  return useSyncExternalStore(subscribeSos, hasEmergency, () => false);
}

/** The index is available while the protected screens are being restored after cancellation. */
export const leave = () => router.dismissTo('/');
/** "Done" and "Back to Drive" go to Drive. */
export const toDrive = leave;
