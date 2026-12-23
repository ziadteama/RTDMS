/** B5: what stands between the driver and full protection, one fix each. Pure. */
import type { StringKey } from '@/i18n';
import { decodeThrottled } from '@/pi/parse';
import type { PiHealth } from '@/pi/types';

/** Major contract version this app speaks (contracts/pi-link). */
export const CONTRACT = 1;

export type Fix = 'resume' | 'keepRunning' | 'permissions' | 'emergency' | 'contacts' | 'calibrate' | 'update' | 'unit' | 'recheck';
export type Problem = { title: StringKey; detail: StringKey; fix: Fix };

export type HealthInputs = {
  paused: boolean;
  /** Paused, but the unit has not confirmed it. */
  unitMayAlert?: boolean;
  online: boolean;
  /** null while connected = the unit's health could not be read. */
  health: PiHealth | null;
  seesFace: boolean;
  calibrationNeeded: boolean;
  crashEnabled: boolean;
  gpsFresh: boolean;
  motionOk: boolean;
  serviceRefused: boolean;
  batteryRestricted: boolean;
  permissionsMissing: boolean;
  contacts: number;
  contactsUnavailable?: boolean;
  exactAlarmsDenied?: boolean;
};

/** The unit itself being away is not listed here: that has its own view. */
export function healthProblems(i: HealthInputs): Problem[] {
  const out: Problem[] = [];
  const add = (title: StringKey, detail: StringKey, fix: Fix) => out.push({ title, detail, fix });
  if (i.paused) add('banner.paused', i.unitMayAlert ? 'live.paused.unitOn' : 'live.paused.sub', 'resume');
  if (i.online) {
    const h = i.health;
    if (!h) add('health.unknown', 'health.unknownSub', 'recheck');
    else {
      if (h.contract !== CONTRACT) add('health.update', 'health.updateSub', 'update');
      if (h.camera !== 'ok') add('health.camera', 'health.cameraSub', 'calibrate');
      if (Object.values(h.models).includes('error')) add('health.part', 'health.partSub', 'unit');
      const throttled = decodeThrottled(h.throttled);
      if (throttled.softTempLimitNow || (throttled.throttledNow && !throttled.underVoltageNow)) add('health.warm', 'health.warmSub', 'recheck');
    }
    if (!i.seesFace && h?.camera !== 'lost') add('health.eyes', 'health.eyesSub', 'calibrate');
    if (i.calibrationNeeded) add('health.calibration', 'drive.calibrateSub', 'calibrate');
  }
  if (i.serviceRefused) add('drive.refused', 'drive.refusedSub', 'keepRunning');
  if (i.permissionsMissing) add('health.permissions', 'health.permissionsSub', 'permissions');
  if (i.batteryRestricted) add('health.battery', 'health.batterySub', 'keepRunning');
  if (!i.crashEnabled) add('drive.crashOff', 'drive.crashDisabled', 'emergency');
  else if (!i.gpsFresh) add('drive.noGps', 'health.noGpsSub', 'recheck');
  else if (!i.motionOk) add('drive.crashOff', 'drive.crashNoMotion', 'recheck');
  if (i.exactAlarmsDenied) add('health.exactAlarms', 'health.exactAlarmsSub', 'recheck');
  if (i.contactsUnavailable) add('health.contactsUnavailable', 'health.contactsUnavailableSub', 'recheck');
  else if (i.contacts === 0) add('health.contacts', 'health.contactsSub', 'contacts');
  return out;
}
