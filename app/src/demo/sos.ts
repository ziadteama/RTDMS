import type { Delivery } from '@/components/delivery-row';
import { useSettings } from '@/state/settings';

// No dialable number or confirmed delivery in a simulation.
const channels: Delivery[] = [
  { channel: 'phone', state: 'UNKNOWN' },
  { channel: 'cloud', state: 'WAITING' },
  { channel: 'push', state: 'NOT_ENROLLED' },
];

export const useSosDemo = () => useSettings(s => s.demo ? channels : null);
