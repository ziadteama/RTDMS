import { router } from 'expo-router';
import { View } from 'react-native';

import { Button } from '@/components/button';
import { Card, CarStage } from '@/components/panel';
import { Screen } from '@/components/screen';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { ConsentStatement } from '@/screens/setup/consent-statement';
import { useSettings } from '@/state/settings';
import { radius, spacing, useTheme } from '@/theme';

export default function Consent() {
  const t = useT();
  const { colors } = useTheme();
  return (
    <Screen>
      <View style={{ backgroundColor: colors.panel.calm.bg, borderRadius: radius.lg, borderCurve: 'continuous', padding: spacing.gutter, gap: spacing.md, alignItems: 'center' }}>
        <CarStage face="ok" style={{ alignSelf: 'stretch', height: 170 }} />
        <Text variant="title" color={colors.panel.calm.fg} align="center">
          {t('onb.hello')}
        </Text>
        <Text color={colors.panel.calm.fg2} align="center">
          {t('onb.helloSub')}
        </Text>
      </View>
      <ConsentStatement />
      <Card>
        <Button
          title={t('onb.consent.agree')}
          size="lg"
          onPress={() => {
            useSettings.getState().set({ consentedAt: Date.now() });
            router.push('/permissions');
          }}
        />
      </Card>
    </Screen>
  );
}
