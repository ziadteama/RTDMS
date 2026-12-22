import { router } from 'expo-router';
import { useEffect } from 'react';
import { View } from 'react-native';

import { RoadScene } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { NightRoad } from '@/components/night-road';
import { Card, useInsets } from '@/components/panel';
import { Screen } from '@/components/screen';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { useSettings, type Role } from '@/state/settings';
import { spacing } from '@/theme';

import { resumeRoute } from './progress';

// FR-CON-1. Selecting a path does not grant consent or complete enrolment.
function choose(role: Exclude<Role, 'both'>) {
  // Someone who already helps a driver keeps that role while setting up their own car.
  const { role: current, set } = useSettings.getState();
  set({ role: role === 'driver' && current === 'both' ? 'both' : role });
  router.push(role === 'driver' ? '/consent' : '/contact/invite');
}

export default function RoleChoice() {
  const t = useT();
  const insets = useInsets();
  // An interrupted setup continues where it stopped; Back returns here.
  useEffect(() => {
    const route = resumeRoute();
    if (route) router.push(route);
  }, []);
  return <Screen contentContainerStyle={{ flexGrow: 1, paddingTop: insets.top }}>
    <Card style={{ flexGrow: 1, justifyContent: 'center', alignItems: 'center', gap: spacing.sm }}>
      <NightRoad wordmark />
      <Text>{t('setup.tagline')}</Text>
      <RoadScene />
    </Card>
    <View>
      <Section>
        <Text variant="title" accessibilityRole="header" style={{ padding: spacing.gutter }}>{t('setup.choose')}</Text>
        <Row label={t('setup.driver')} detail={t('setup.driverHint')} icon="live" chevron onPress={() => choose('driver')} />
        <Row label={t('setup.contact')} detail={t('setup.contactHint')} icon="person" chevron onPress={() => choose('contact')} />
      </Section>
    </View>
  </Screen>;
}
