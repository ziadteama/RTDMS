import { driveView, type DriveInputs } from './monitor-view';

const fine: DriveInputs = {
  sos: false, paused: false, serviceRefused: false, connection: 'online', btOff: false, state: 'attentive',
  pattern: 'none', calibrationNeeded: false, noGps: false, gap: false,
};

test('active SOS, then the alert, then lost protection, then normal', () => {
  const everything: DriveInputs = { ...fine, sos: true, pattern: 'max', noGps: true, gap: true };
  expect(driveView(everything)).toBe('sos');
  expect(driveView({ ...everything, sos: false })).toBe('alert');
  expect(driveView({ ...everything, sos: false, pattern: 'none' })).toBe('noGps');
  expect(driveView(fine)).toBe('ready');
});

test.each<[Partial<DriveInputs>, string]>([
  [{ paused: true, connection: 'offline' }, 'paused'],
  [{ serviceRefused: true }, 'refused'],
  [{ connection: 'connecting' }, 'connecting'],
  [{ connection: 'offline' }, 'offline'],
  [{ connection: 'offline', btOff: true }, 'btOff'],
  [{ state: 'noFace', noGps: true }, 'noFace'],
  [{ noGps: true, calibrationNeeded: true }, 'noGps'],
  [{ calibrationNeeded: true, gap: true }, 'calibrate'],
  [{ gap: true }, 'gap'],
  [{ state: 'starting' }, 'starting'],
])('%o shows %s', (patch, view) => {
  expect(driveView({ ...fine, ...patch })).toBe(view);
});

test('an alert left over from a lost unit is not shown', () => {
  expect(driveView({ ...fine, connection: 'offline', pattern: 'max' })).toBe('offline');
});
