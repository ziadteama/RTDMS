import { router } from 'expo-router';

import { Button } from '@/components/button';
import { TitleCard } from '@/components/flow';
import { RoadScene } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';
import { useSettings } from '@/state/settings';

import { clearSteps, useSetupStep } from './progress';
import { SetupPage } from './setup-page';

/** Finishing flips the route guard: the tabs replace setup, and monitoring starts. */
function finish() {
  clearSteps();
  useSettings.getState().set({ onboarded: true });
}

export default function Ready() {
  const t = useT();
  useSetupStep('/ready');
  return (
    <SetupPage step="ready" actions={<Button title={t('ready.go')} onPress={finish} />}>
      <TitleCard title={t('ready.title')} copy={t('ready.copy')}>
        <RoadScene />
      </TitleCard>
      <Section title={t('ready.before')}>
        {/* FR-DRV-4. The health page exists only after setup, so finish first. */}
        <Row
          icon="check"
          label={t('ready.check')}
          detail={t('ready.checkCopy')}
          chevron
          onPress={() => { finish(); setTimeout(() => router.push('/health'), 0); }}
        />
      </Section>
    </SetupPage>
  );
}
