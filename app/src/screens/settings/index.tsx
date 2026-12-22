import { HeaderPanel, useInsets } from '@/components/panel';
import { Screen } from '@/components/screen';
import { useT } from '@/i18n';
import { useLive } from '@/state/live';
import { TAB_BAR } from '@/theme';

import { AboutSection } from './about-section';
import { AlertsSection } from './alerts-section';
import { AppSection } from './app-section';
import { EmergencySection } from './emergency-section';
import { PrivacySection } from './privacy-section';
import { UnitSection } from './unit-section';

export function Settings() {
  const t = useT();
  const insets = useInsets();
  const online = useLive((s) => s.connection === 'online');
  return (
    <Screen contentContainerStyle={{ paddingBottom: insets.bottom + TAB_BAR.space }}>
      <HeaderPanel title={t('settings.title')} sub={t(online ? 'live.connected' : 'live.notConnected')} face={online ? 'ok' : 'offline'} />
      <UnitSection />
      <AlertsSection />
      <EmergencySection />
      <PrivacySection />
      <AppSection />
      <AboutSection />
    </Screen>
  );
}
