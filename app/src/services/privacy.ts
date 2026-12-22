/**
 * FR-SET-3 delete all data: the unit's ownership when it is in reach, everything on this phone, then
 * the cloud registrations. What the cloud has not confirmed stays pending and is retried.
 */
import { getBleLink } from '@/pi/ble';
import type { BleLink } from '@/pi/ble/types';
import { forgetUnit } from '@/pi/pairing';
import { db } from '@/state/db';
import { getCloudInstall, getContactInstall, getPendingDeletion, setPendingDeletion, useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { clearKv } from '@/state/storage';

import { removeClipFiles, removeExport } from './clips-files';
import { resetContact } from './contact-role';
import { createCloudSession, type SessionDeps } from './relay/session';
import { resetCloudJobs } from './sos-cloud';
import { active, clearSos, snapshots } from './sos-controller';
import { sosProtected } from './trips-data';

/** True also when the SOS state cannot be read: then nothing may be deleted. */
export function sosRunning(): boolean {
  try {
    return !sosProtected() || snapshots().some(active);
  } catch {
    return true;
  }
}

/** True when nothing is left to delete in the cloud. */
export async function retryCloudDeletion(deps: SessionDeps = {}): Promise<boolean> {
  for (const install of getPendingDeletion()) {
    const cloud = createCloudSession({ ...deps, baseUrl: () => install.url, store: { read: () => install, write: () => {} } });
    if (await cloud.remove()) setPendingDeletion(getPendingDeletion().filter((p) => p.id !== install.id));
  }
  return getPendingDeletion().length === 0;
}

export type Deletion =
  | { state: 'blocked' }
  | { state: 'done'; cloudPending: boolean; unitKept: boolean };

export async function deleteEverything(link: () => BleLink = getBleLink, deps: SessionDeps = {}): Promise<Deletion> {
  if (sosRunning()) return { state: 'blocked' };
  const { bleName, demo } = useSettings.getState();
  const unitKept = !!bleName && !demo && (await forgetUnit(link()).catch(() => 'unreachable')) !== 'forgotten';
  // An SOS may have started while the unit was being asked.
  if (sosRunning()) return { state: 'blocked' };
  clearSos();
  const installs = [getCloudInstall(), getContactInstall()].flatMap((i) => i ?? []);
  setPendingDeletion([...getPendingDeletion(), ...installs]);
  for (const clip of db.clips()) removeClipFiles(clip.incidentId);
  removeExport();
  db.wipe();
  useSecure.getState().wipe();
  resetCloudJobs();
  resetContact();
  useSettings.getState().reset();
  clearKv();
  return { state: 'done', cloudPending: !(await retryCloudDeletion(deps)), unitKept };
}
