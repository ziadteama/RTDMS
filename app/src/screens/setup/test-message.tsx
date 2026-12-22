import { UnavailablePage } from '@/components/unavailable-page';
import { t } from '@/i18n';

export default function TestMessage() {
  return <UnavailablePage title={t('setup.page.test-message')} />;
}
