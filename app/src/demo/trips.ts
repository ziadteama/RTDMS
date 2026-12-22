import type { Clip } from '@/state/db-api';
import { useSettings } from '@/state/settings';

export { seedDemoHistory } from './seed';

const crash = { tripId: null, kind: 'crash', size: 16_000_000, expiresAt: null } as const;
// Tue 22 Dec 2026, local time
const clips: Clip[] = [
  { ...crash, incidentId: 'demo-unit', eventTime: new Date(2026, 11, 22, 17, 34).getTime(), downloaded: 0, path: null, state: 'unit' },
  { ...crash, incidentId: 'demo-clip', eventTime: new Date(2026, 11, 22, 8, 42).getTime(), downloaded: 16_000_000, path: null, state: 'downloaded' },
];

export const useTripsDemo = () => useSettings(s => s.demo ? clips : null);
