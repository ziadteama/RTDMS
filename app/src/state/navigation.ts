import type { Role } from './settings';

// FR-CON-1, FR-DRV-3, FR-SOS-1. The same decision protects deep links and cold launches.
export function destination(onboarded: boolean, role: Role, emergency: boolean, moving: boolean) {
  if (emergency) return '/sos';
  if (!onboarded) return '/role';
  if (role === 'contact') return '/contact/inbox';
  return moving ? '/driving' : '/live';
}
