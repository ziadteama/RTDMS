import { useSettings } from '@/state/settings';

/** E3 only exists for a unit that can update itself; demo mode shows what that looks like. */
export const UPDATE_STATES = ['current', 'available', 'moving', 'downloading', 'restarting', 'done', 'rollback', 'failed', 'offline'] as const;
export type UpdateState = (typeof UPDATE_STATES)[number];

const update = { version: '1.0', next: '1.1', percent: 64 };

export const useSettingsDemo = () => useSettings((s) => (s.demo ? update : null));
