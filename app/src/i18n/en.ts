import { common } from './common';
import { setup } from './setup';
import { drive } from './drive';
import { sos } from './sos';
import { trips } from './trips';
import { settings } from './settings';
import { contact } from './contact';

export const en = { ...common, ...setup, ...drive, ...sos, ...trips, ...settings, ...contact } as const;
export type StringKey = keyof typeof en;
