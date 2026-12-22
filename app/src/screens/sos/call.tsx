// C4, FR-SOS-7: tap to call. It opens the dialler and never places a call by itself.
import { useState } from 'react';
import { Linking } from 'react-native';

import { Button } from '@/components/button';
import { GuidedPage, Scene, TitleCard } from '@/components/flow';
import { StatusIcon } from '@/components/illustrations';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { silenceCrashAlarm } from '@/services/crash-alarm';
import { useSettings } from '@/state/settings';
import { touch, useTheme } from '@/theme';

import { leave, toDrive, useSos } from './use-sos';

export default function Call() {
  const t = useT();
  const { colors } = useTheme();
  const n = useSettings((s) => s.emergencyNumber);
  const [failed, setFailed] = useState(false);
  // During a countdown the way out is back to it, so it can still be cancelled.
  const counting = useSos()?.stage === 'COUNTDOWN';
  const dial = () => {
    silenceCrashAlarm(); // the call must be audible
    void Linking.openURL(`tel:${n}`).then(() => setFailed(false), () => setFailed(true));
  };
  return (
    <GuidedPage title={t('call.title')} onBack={leave}>
      <Scene>
        <StatusIcon glyph="phone" color={colors.text} size={touch.min} />
        <Text variant="countdown">{n}</Text>
      </Scene>
      <TitleCard title={t('call.heading')} copy={t('call.copy', { n })}>
        <Button title={t('call.button', { n })} size="lg" onPress={dial} />
        {failed ? <Text variant="caption" accessibilityRole="alert">{t('call.failed', { n })}</Text> : null}
        <Button title={t(counting ? 'call.backSos' : 'call.back')} variant="ghost" onPress={counting ? leave : toDrive} />
      </TitleCard>
    </GuidedPage>
  );
}
