import { router } from 'expo-router';

import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';

/** The Settings home entry for E4 (screens/settings/alerts). */
export function AlertsSection() {
  const t = useT();
  return (
    <Section>
      <Row icon="notifications" label={t('settings.alerts')} chevron onPress={() => router.push('/settings/alerts')} />
    </Section>
  );
}
