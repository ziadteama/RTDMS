import { UnavailablePage } from '@/components/unavailable-page';
import { t } from '@/i18n';

export default function Ready() {
  return <UnavailablePage title={t('setup.page.ready')} />;
}
