import type { Clip } from '@/state/db-api';
import { useSettings } from '@/state/settings';

export { seedDemoHistory } from './seed';

const clips: Clip[] = [{
  incidentId: 'demo-clip', tripId: null, kind: 'crash', eventTime: null, size: 16_000_000,
  downloaded: 10_000_000, path: null, state: 'paused', expiresAt: null,
}];

export const useTripsDemo = () => useSettings(s => s.demo ? clips : null);
