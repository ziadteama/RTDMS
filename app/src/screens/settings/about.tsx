/** E9. Seven taps on the version open Diagnostics, which is for the Sahi team only. */
import Constants from 'expo-constants';
import { router } from 'expo-router';
import { useRef } from 'react';

import { Scene } from '@/components/flow';
import { RoadScene } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { NightRoad } from '@/components/night-road';
import { Text } from '@/components/text';
import { useT } from '@/i18n';

import { Page } from './page';

export default function About() {
  const t = useT();
  const taps = useRef(0);
  const last = useRef(0);
  const tap = () => {
    const now = Date.now();
    taps.current = now - last.current > 2000 ? 1 : taps.current + 1;
    last.current = now;
    if (taps.current < 7) return;
    taps.current = 0;
    router.push('/diagnostics');
  };
  return (
    <Page title={t('settings.about')}>
      <Scene>
        <NightRoad wordmark />
        <Text>{t('about.tagline')}</Text>
        <RoadScene />
      </Scene>
      <Section title={t('about.what')}>
        <Row label={t('settings.version')} value={Constants.expoConfig?.version ?? t('common.unknown')} onPress={tap} />
        <Row icon="info" label={t('settings.privacy')} chevron onPress={() => router.push('/privacy')} />
      </Section>
    </Page>
  );
}
