import { driverState } from '@/pi/alert';
import { DemoTransport } from '@/pi/transport';
import type { PiAlert, PiStatus } from '@/pi/types';

import { pickDemo, type DemoPick } from './hold';

afterEach(() => pickDemo('drive'));

test.each<[DemoPick, string, string]>([
  ['normal', 'none', 'attentive'],
  ['distracted', 'short_beep', 'distracted'],
  ['call', 'continuous', 'phone'],
  ['texting', 'continuous', 'phone'],
  ['drowsy', 'repeated', 'drowsy'],
  ['max', 'max', 'drowsy'],
  ['noFace', 'none', 'noFace'],
  ['unresponsive', 'max', 'drowsy'],
])('%s is held with its alert', async (pick, pattern, state) => {
  const pi = new DemoTransport();
  pickDemo(pick);
  expect(((await pi.get('/alert')) as PiAlert).pattern).toBe(pattern);
  expect(driverState((await pi.get('/status')) as PiStatus, true)).toBe(state);
});

test.each(['unresponsive', 'crash'] as const)('%s asks for an SOS, the other picks do not', async (pick) => {
  const pi = new DemoTransport();
  pickDemo(pick);
  expect(((await pi.get('/alert')) as PiAlert).emergency).toBe(pick);
  pickDemo('max');
  expect(((await pi.get('/alert')) as PiAlert).emergency).toBeUndefined();
});

test('each pick is a new episode, also the same one again, and the drive has none', async () => {
  const pi = new DemoTransport();
  const episode = async () => ((await pi.get('/alert')) as PiAlert).episode;
  pickDemo('drowsy');
  const first = await episode();
  expect(await episode()).toBe(first);
  pickDemo('drowsy');
  expect(await episode()).not.toBe(first);
  pickDemo('drive');
  expect(await episode()).toBeNull();
});
