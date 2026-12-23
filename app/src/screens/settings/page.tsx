/** What the Settings pages share: the header with back, and pages that open in place. */
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState, type ReactNode } from 'react';
import { BackHandler } from 'react-native';

import { GuidedPage } from '@/components/flow';

export const back = () => (router.canGoBack() ? router.back() : router.replace('/settings'));

export function Page({ title, onBack = back, actions, children }: {
  title: string; onBack?: () => void; actions?: ReactNode; children: ReactNode;
}) {
  return <GuidedPage title={title} onBack={onBack} actions={actions}>{children}</GuidedPage>;
}

/** A step inside one screen; Android back closes the step first. */
export function useSubview<T>() {
  const [view, setView] = useState<T | null>(null);
  useFocusEffect(useCallback(() => {
    if (view === null) return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { setView(null); return true; });
    return () => sub.remove();
  }, [view]));
  return [view, setView] as const;
}
