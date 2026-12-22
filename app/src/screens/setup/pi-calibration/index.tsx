import { router } from 'expo-router';
import { useWindowDimensions, View } from 'react-native';

import { Button } from '@/components/button';
import type { Face } from '@/components/car';
import { LiveView } from '@/components/live-view';
import { Card, CarStage, PanelStatusBar, RoundIconButton, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { pi } from '@/services/pi';
import { radius, spacing, useTheme } from '@/theme';

import { stepCopy, type State } from './machine';
import { usePiCalibration } from './use-pi-calibration';

/** The car does what the driver should do, so the step is clear without reading. */
function calibrationFace({ phase, step }: State, online: boolean): Face {
  if (phase === 'done') return 'drive';
  if (phase === 'failed' || step === 'waiting_face') return 'noFace';
  if (phase === 'following' && (step === 'closed' || step === 'countdown_closed')) return 'closed';
  return online ? 'ok' : 'offline';
}

function Instruction({ phase, step, left, online }: State & { online: boolean }) {
  const t = useT();
  const { colors } = useTheme();
  if (phase === 'intro')
    return (
      <View style={{ gap: spacing.sm }}>
        <Text variant="title">{t(online ? 'cal.introTitle' : 'live.notConnected')}</Text>
        <Text tone="secondary">{t(online ? 'cal.intro' : 'banner.offlineHint')}</Text>
      </View>
    );
  if (phase === 'done') return <Text variant="title">{t('cal.done')}</Text>;
  if (phase === 'failed')
    return (
      <Text variant="headline" color={colors.alert.continuous} selectable>
        {t('cal.failed')}
      </Text>
    );
  return (
    <View style={{ gap: spacing.xs, minHeight: 130 }} accessibilityLiveRegion="assertive">
      <Text variant="title">{step ? t(stepCopy[step]) : t('cal.starting')}</Text>
      {phase === 'following' && left !== null ? <Text variant="metric">{`${Math.ceil(left)} s`}</Text> : null}
    </View>
  );
}

export function PiCalibrationScreen({ onDone = () => router.back(), isOnboarding = false }: { onDone?: () => void; isOnboarding?: boolean }) {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { height } = useWindowDimensions();
  const calibration = usePiCalibration();
  const { phase, step, online, start } = calibration;
  // The camera picture helps to sit right before the run and to find a lost face, not during it.
  const framing = phase === 'intro' || phase === 'failed' || step === 'waiting_face';
  const url = framing && online ? pi().streamUrl() : null;
  return (
    <View style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + spacing.xs }}>
      <View style={{ flex: 1, minHeight: Math.min(200, height * 0.25), backgroundColor: colors.panel.calm.bg, borderRadius: radius.lg, borderCurve: 'continuous', overflow: 'hidden', paddingTop: isOnboarding ? 0 : insets.top + spacing.xs }}>
        {/* in onboarding the stack header above already has the title and the way back */}
        {isOnboarding ? null : (
          <View style={{ flexDirection: 'row', alignItems: 'center', paddingHorizontal: spacing.xs }}>
            <PanelStatusBar dark={scheme === 'light'} />
            <RoundIconButton icon="dismiss" label={t('common.cancel')} color={colors.panel.calm.fg} onPress={onDone} />
            <Text variant="headline" color={colors.panel.calm.fg} accessibilityRole="header">
              {t('cal.title')}
            </Text>
          </View>
        )}
        <View style={{ flex: 1, margin: spacing.md }}>
          <CarStage face={calibrationFace(calibration, online)} style={{ flex: 1 }} />
          {url ? (
            <View style={{ position: 'absolute', top: 0, bottom: 0, start: 0, end: 0 }}>
              <LiveView url={url} label={t('live.camera')} />
            </View>
          ) : null}
        </View>
      </View>
      <Card>
        <Instruction {...calibration} />
        {phase === 'intro' || phase === 'failed' ? (
          <Button title={phase === 'failed' ? t('cal.again') : t('cal.start')} size="lg" disabled={!online} onPress={() => void start()} />
        ) : null}
        {phase === 'done' ? <Button title={t('cal.close')} size="lg" onPress={onDone} /> : null}
        {isOnboarding && phase !== 'done' ? <Button title={t('cal.skip')} variant="ghost" onPress={onDone} /> : null}
      </Card>
    </View>
  );
}
