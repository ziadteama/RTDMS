import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { View } from 'react-native';

import { Button } from '@/components/button';
import type { Face } from '@/components/car';
import { Scene, TitleCard } from '@/components/flow';
import { DashboardUnit } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { LiveView } from '@/components/live-view';
import { Card, CarStage } from '@/components/panel';
import { ProgressBar } from '@/components/progress-bar';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { useDrivingLock } from '@/screens/drive/use-driving-lock';
import { pi } from '@/services/pi';
import { startPoller } from '@/services/poller';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { radius, spacing, useTheme } from '@/theme';

import { SetupPage } from '../setup-page';
import type { State } from './machine';
import { usePiCalibration } from './use-pi-calibration';

/** Step length from FR-UNT-3; the seconds left always come from the unit. */
const OPEN_S = 10;
const CLOSED_S = 3;

/** Unit video over a car that does what the driver should do (there is no video over Bluetooth). */
function Preview({ face, video }: { face: Face; video: boolean }) {
  const t = useT();
  const { colors } = useTheme();
  const url = video ? pi().streamUrl() : null;
  const token = useSecure((s) => s.piToken);
  return (
    <Card style={{ flexGrow: 1, minHeight: 240, padding: spacing.sm, gap: spacing.xs, backgroundColor: colors.panel.calm.bg }}>
      <View style={{ flex: 1, borderRadius: radius.md, overflow: 'hidden' }}>
        <CarStage face={face} style={{ flex: 1 }} />
        {url ? (
          <View style={{ position: 'absolute', top: 0, bottom: 0, start: 0, end: 0 }}>
            <LiveView url={url} token={token} label={t('live.camera')} />
          </View>
        ) : null}
      </View>
      <Text variant="caption" color={colors.panel.calm.fg2}>{t('cal.view')}</Text>
    </Card>
  );
}

function view({ phase, step }: State): { title: StringKey; copy?: StringKey; face: Face } {
  if (phase === 'starting' && !step) return { title: 'cal.starting', face: 'ok' };
  if (step === 'waiting_face') return { title: 'cal.framing', copy: 'cal.waitingFace', face: 'noFace' };
  if (step === 'countdown_closed' || step === 'closed') return { title: 'cal.step2', copy: 'cal.closedCopy', face: 'closed' };
  return { title: 'cal.step1', copy: 'cal.openCopy', face: 'ok' };
}

export function PiCalibrationScreen({ onDone = () => router.back(), isOnboarding = false }: { onDone?: () => void; isOnboarding?: boolean }) {
  const t = useT();
  const calibration = usePiCalibration();
  const { phase, step, left, online, start, rejected } = calibration;
  const [framing, setFraming] = useState(false);
  const face = useLive((s) => s.status?.face === true);
  const onboarded = useSettings((s) => s.onboarded);
  const moving = useDrivingLock();
  // The app's own poller starts after setup; during setup this screen needs the unit's reports.
  useEffect(() => (onboarded ? undefined : startPoller()), [onboarded]);

  const skip = isOnboarding ? <Button title={t('cal.skip')} variant="ghost" onPress={onDone} /> : null;
  const page = (children: React.ReactNode) => (
    <SetupPage step="calibrate" progress={isOnboarding}>{children}</SetupPage>
  );
  const run = () => { setFraming(false); void start(); };

  if (phase === 'done') {
    return page(
      <TitleCard title={t('cal.done')} copy={t('cal.doneCopy')}>
        <CarStage face="ok" style={{ height: 200 }} />
        <Button title={t('onb.continue')} onPress={onDone} />
      </TitleCard>,
    );
  }
  if (phase === 'failed') {
    return page(
      <>
        <Scene><DashboardUnit mode={rejected ? 'focus' : 'failed'} /></Scene>
        <TitleCard title={t(rejected ? 'cal.poor' : 'cal.failed')} copy={t(rejected ? 'cal.poorCopy' : 'cal.failedCopy')}>
          <Button title={t('cal.again')} disabled={!online} onPress={run} />
          {!rejected && onboarded ? <Button title={t('cal.checkUnit')} variant="ghost" onPress={() => router.push('/health')} /> : null}
          {skip}
        </TitleCard>
      </>,
    );
  }
  const video = online && !moving;
  if (phase === 'intro') {
    return page(
      <>
        <Preview face={online ? (framing && !face ? 'noFace' : 'ok') : 'offline'} video={video} />
        {framing ? (
          <TitleCard title={t('cal.framing')} copy={t('cal.framingCopy')}>
            <Section>
              <Row icon={face ? 'check' : 'close'} label={t('cal.face')} detail={t(face ? 'cal.ready' : 'cal.notReady')} />
            </Section>
            <Button title={t('onb.continue')} disabled={!online || !face} onPress={run} />
            {skip}
          </TitleCard>
        ) : (
          <TitleCard title={t(online ? 'cal.introTitle' : 'live.notConnected')} copy={t(online ? 'cal.intro' : 'banner.offlineHint')}>
            <Button title={t('cal.start')} disabled={!online || moving} onPress={() => setFraming(true)} />
            {skip}
          </TitleCard>
        )}
      </>,
    );
  }
  const now = view(calibration);
  const total = step === 'open' ? OPEN_S : step === 'closed' ? CLOSED_S : null;
  return page(
    <>
      <Preview face={online ? now.face : 'offline'} video={video} />
      <View accessibilityLiveRegion="assertive">
        <TitleCard title={t(now.title)} copy={now.copy ? t(now.copy) : undefined}>
          {total !== null && left !== null ? (
            <ProgressBar label={t(step === 'open' ? 'cal.eyesOpen' : 'cal.eyesClosed')} value={Math.max(0, total - left)} max={total} />
          ) : null}
          {phase === 'following' && left !== null ? <Text variant="metric">{t('cal.left', { s: Math.ceil(left) })}</Text> : null}
          {skip}
        </TitleCard>
      </View>
    </>,
  );
}
