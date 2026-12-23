import { useT } from '@/i18n';

import { EmergencySection } from './emergency-section';
import { Page } from './page';

export default function Emergency() {
  const t = useT();
  return <Page title={t('settings.emergency')}><EmergencySection /></Page>;
}
