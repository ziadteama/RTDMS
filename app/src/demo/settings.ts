import type { ContactInfo } from '@/state/db-api';
import { useSettings } from '@/state/settings';

const contacts: ContactInfo[] = [{
  id: 'demo-contact', role: 'sms', active: true, enrolment: 'unknown', lastTest: null,
}];

export const useSettingsDemo = () => useSettings(s => s.demo ? contacts : null);
