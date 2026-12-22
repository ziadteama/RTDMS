import { UnavailablePage } from '@/components/unavailable-page';
import { t } from '@/i18n';

export default function Health() {
  return <UnavailablePage title={t('drive.page.health')} />;
}
