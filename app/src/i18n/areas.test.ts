import { common } from './common';
import { contact } from './contact';
import { drive } from './drive';
import { en } from './en';
import { settings } from './settings';
import { setup } from './setup';
import { sos } from './sos';
import { trips } from './trips';

it('no two areas define the same text: the later one would silently replace the other', () => {
  const keys = [common, setup, drive, sos, trips, settings, contact].flatMap((area) => Object.keys(area));
  expect(keys.filter((key, i) => keys.indexOf(key) !== i)).toEqual([]);
  expect(Object.keys(en)).toHaveLength(keys.length);
});
