import { router } from 'expo-router';

import { Button } from '@/components/button';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { useSettings } from '@/state/settings';
import { spacing, useTheme } from '@/theme';

import { ConsentStatement } from './consent-statement';
import { SetupPage } from './setup-page';

export default function Consent() {
  const t = useT();
  const { colors } = useTheme();
  return (
    <SetupPage
      step="consent"
      actions={
        <Button
          title={t('onb.consent.agree')}
          onPress={() => {
            useSettings.getState().set({ consentedAt: Date.now() });
            router.push('/permissions');
          }}
        />
      }
    >
      <Card style={{ backgroundColor: colors.panel.calm.bg, gap: spacing.xs }}>
        <Text variant="title" accessibilityRole="header" color={colors.panel.calm.fg}>{t('onb.hello')}</Text>
        <Text color={colors.panel.calm.fg2}>{t('onb.helloSub')}</Text>
      </Card>
      <ConsentStatement />
    </SetupPage>
  );
}
