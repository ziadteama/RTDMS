import { router } from 'expo-router';
import { View } from 'react-native';

import { RoadScene } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { NightRoad } from '@/components/night-road';
import { useInsets } from '@/components/panel';
import { Screen } from '@/components/screen';
import { Text } from '@/components/text';
import { t } from '@/i18n';
import { useSettings, type Role } from '@/state/settings';
import { spacing, useTheme } from '@/theme';

// FR-CON-1. Selecting a path does not grant consent or complete enrolment.
function choose(role: Exclude<Role, 'both'>) {
  useSettings.getState().set({ role });
  router.push(role === 'driver' ? '/consent' : '/contact/invite');
}

export default function RoleChoice() {
  const { colors } = useTheme();
  const insets = useInsets();
  return <Screen contentContainerStyle={{ flexGrow: 1, paddingTop: insets.top }}>
    <View style={{ flexGrow: 1, justifyContent: 'center', alignItems: 'center', gap: spacing.sm }}>
      <NightRoad wordmark width={172} />
      <Text color={colors.onInkMuted}>{t('setup.tagline')}</Text>
      <RoadScene />
    </View>
    <Section>
      <Text variant="title" accessibilityRole="header" style={{ padding: spacing.gutter }}>{t('setup.choose')}</Text>
      <Row label={t('setup.driver')} detail={t('setup.driverHint')} icon="live" chevron onPress={() => choose('driver')} />
      <Row label={t('setup.contact')} detail={t('setup.contactHint')} icon="person" chevron onPress={() => choose('contact')} />
    </Section>
  </Screen>;
}
