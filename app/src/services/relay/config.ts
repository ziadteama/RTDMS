import Constants from 'expo-constants';

import { useSettings } from '@/state/settings';

/**
 * Base URL of the cloud SOS service (…/v2 excluded) from build configuration:
 * `EXPO_PUBLIC_SOS_URL` or `expo.extra.sosUrl`. Null = the cloud path is not set up.
 */
export function getCloudUrl(): string | null {
  if (useSettings.getState().demo) return null;
  const extra = (Constants.expoConfig?.extra ?? {}) as Record<string, unknown>;
  const url = process.env.EXPO_PUBLIC_SOS_URL?.trim() || (typeof extra.sosUrl === 'string' ? extra.sosUrl.trim() : '');
  return url ? url.replace(/\/+$/, '') : null;
}
