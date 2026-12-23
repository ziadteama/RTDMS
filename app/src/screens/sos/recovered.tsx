// C5, FR-SOS-5: the SOS finished while the app was not running.
import { Redirect, router } from 'expo-router';

import { Button } from '@/components/button';
import { GuidedPage, Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { useT } from '@/i18n';
import { sentCount } from '@/services/emergency';

import { leave, useSos } from './use-sos';

export default function Recovered() {
  const t = useT();
  const row = useSos();
  // "Already sent" needs evidence that something was.
  if (!row || !sentCount(row)) return <Redirect href="/sos/delivery" />;
  return (
    <GuidedPage title={t('sos.page.emergency')} onBack={leave}>
      <Scene><Envelope glyph="sent" /></Scene>
      <TitleCard title={t('recovered.title')} copy={t('recovered.copy')}>
        <Button title={t('recovered.check')} size="lg"
          onPress={() => router.replace({ pathname: '/sos/delivery', params: { incident: String(row.id) } })} />
      </TitleCard>
    </GuidedPage>
  );
}
