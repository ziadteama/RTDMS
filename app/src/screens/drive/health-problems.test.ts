import { healthAt } from '@/demo/scenario';
import { en } from '@/i18n/en';

import { healthProblems, type HealthInputs } from './health-problems';

const fine: HealthInputs = {
  paused: false, online: true, health: healthAt(1, 100), seesFace: true, calibrationNeeded: false, crashEnabled: true,
  gpsFresh: true, motionOk: true, serviceRefused: false, batteryRestricted: false, permissionsMissing: false, contacts: 2,
};
const fixes = (patch: Partial<HealthInputs>) => healthProblems({ ...fine, ...patch }).map((p) => p.fix);

test('a healthy setup has no problems', () => expect(healthProblems(fine)).toEqual([]));

test.each<[Partial<HealthInputs>, string]>([
  [{ health: null }, 'recheck'],
  [{ health: { ...fine.health!, contract: 2 } }, 'update'],
  [{ health: { ...fine.health!, camera: 'lost' } }, 'calibrate'],
  [{ health: { ...fine.health!, throttled: 0b1000 } }, 'recheck'],
  [{ seesFace: false }, 'calibrate'],
  [{ calibrationNeeded: true }, 'calibrate'],
  [{ crashEnabled: false }, 'emergency'],
  [{ gpsFresh: false }, 'recheck'],
  [{ contacts: 0 }, 'contacts'],
  [{ permissionsMissing: true }, 'permissions'],
  [{ batteryRestricted: true }, 'keepRunning'],
  [{ serviceRefused: true }, 'keepRunning'],
  [{ paused: true }, 'resume'],
])('%o is one problem with one fix', (patch, fix) => {
  const out = healthProblems({ ...fine, ...patch });
  expect(out.map((p) => p.fix)).toEqual([fix]);
  expect(en[out[0]!.title]).toBeTruthy();
});

test('without the unit only the phone’s own problems are listed', () => {
  expect(fixes({ online: false, health: null, seesFace: false, gpsFresh: false })).toEqual(['recheck']);
});

test('Detection health explains exact alarm denial and unreadable contacts while offline', () => {
  expect(healthProblems({ ...fine, online: false, contacts: 0, contactsUnavailable: true, exactAlarmsDenied: true })
    .map((p) => p.title)).toEqual(['health.exactAlarms', 'health.contactsUnavailable']);
});
