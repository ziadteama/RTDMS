import type { ContactRequest } from '@/services/relay/contact-role';
import { useSettings } from '@/state/settings';

const request = (id: string, status: ContactRequest['status'], hoursAgo: number, loaded: number): ContactRequest => {
  const createdAt = loaded - hoursAgo * 3_600_000;
  return {
    id, kind: 'crash', status, driverName: 'Demo driver', driverPhone: null, createdAt, onIt: false,
    locationExpiresAt: createdAt + 86_400_000, location: { lat: 30.4659, lon: 31.1848, at: createdAt },
  };
};
const loaded = Date.now();
const inbox = [request('demo-current', 'active', 0, loaded), request('demo-closed', 'retracted', 30, loaded)];

export const useContactDemo = () => useSettings(s => s.demo ? inbox : null);
