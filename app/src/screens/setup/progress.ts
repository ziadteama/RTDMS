/** Where an interrupted first run continues (A9). Cleared once setup is finished. */
import { useEffect } from 'react';

import { useSettings } from '@/state/settings';
import { kv } from '@/state/storage';

const KEY = 'sahi.setup';
const ROUTES = ['/permissions', '/keep-running', '/connect', '/eye-calibration', '/emergency-contacts', '/ready'] as const;
export type SetupRoute = (typeof ROUTES)[number];

export function saveStep(route: SetupRoute) {
  if (!useSettings.getState().onboarded) void kv.setItem(KEY, route);
}

export function clearSteps() {
  void kv.removeItem(KEY);
}

/** Null when there is nothing to resume: finished, no consent yet, or a contact. */
export function resumeRoute(): SetupRoute | null {
  const { onboarded, consentedAt, role } = useSettings.getState();
  if (onboarded || !consentedAt || role === 'contact') return null;
  const saved = kv.getItem(KEY) as string | null;
  return ROUTES.find((r) => r === saved) ?? '/permissions';
}

export function useSetupStep(route: SetupRoute) {
  useEffect(() => saveStep(route), [route]);
}
