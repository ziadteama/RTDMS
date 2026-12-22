/** E2: your unit. Forgetting it is done only once the unit confirms (FR-UNT-6). */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Scene, TitleCard } from '@/components/flow';
import { DashboardUnit } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { getBleLink } from '@/pi/ble';
import { clearPairing, forgetUnit } from '@/pi/pairing';
import { useNeedsPairing } from '@/services/ble-link';
import { useLive } from '@/state/live';
import { useSettings } from '@/state/settings';

import { Page, useSubview } from './page';
import { UnitSection } from './unit-section';

export default function Unit() {
  const t = useT();
  const online = useLive((s) => s.connection === 'online');
  const bleName = useSettings((s) => s.bleName);
  const needsPairing = useNeedsPairing();
  const [reset, setReset] = useSubview<'reset'>();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<StringKey | null>(null);

  const forget = async () => {
    setConfirm(false);
    setNote(null);
    // A unit reached only over Wi-Fi was never claimed: there is nothing to release on it.
    if (!bleName) {
      clearPairing();
      return setNote('unit.forgotten');
    }
    setBusy(true);
    const result = await forgetUnit(getBleLink()).catch(() => 'unreachable' as const);
    setBusy(false);
    setNote(result === 'forgotten' ? 'unit.forgotten' : result === 'refused' ? 'unit.forgetRefused' : 'unit.forgetUnreachable');
  };

  if (reset) {
    return (
      <Page title={t('settings.unit')} onBack={() => setReset(null)}>
        <Scene><DashboardUnit mode="lock" /></Scene>
        <TitleCard title={t('unit.lostTitle')} copy={t('unit.lostCopy')}>
          <Button title={t('unit.startPairing')} onPress={() => router.push('/pair')} />
          <Button title={t('unit.backToUnit')} variant="ghost" onPress={() => setReset(null)} />
        </TitleCard>
      </Page>
    );
  }

  const feedback = note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(note)}</Text> : null;
  return (
    <Page title={t('settings.unit')}>
      {needsPairing ? (
        <>
          <Scene><DashboardUnit mode="lock" /></Scene>
          <TitleCard title={t('unit.pairAgain')} copy={t('unit.pairAgainCopy')}>
            <Button title={t('unit.pairAgainButton')} onPress={() => router.push('/pair')} />
          </TitleCard>
        </>
      ) : online ? (
        <>
          <Scene caption={t(bleName ? 'unit.paired' : 'settings.connected')}><DashboardUnit mode="check" /></Scene>
          <UnitSection onForget={() => setConfirm(true)} />
        </>
      ) : (
        <>
          <Scene><DashboardUnit mode="minus" /></Scene>
          <TitleCard title={t('unit.offline')} copy={t('unit.offlineCopy')}>
            <Button title={t('unit.tryAgain')} onPress={() => router.push('/health')} />
          </TitleCard>
        </>
      )}
      {busy || note ? <TitleCard title={t(busy ? 'unit.forgetting' : 'unit.result')}>{feedback}</TitleCard> : null}
      {!online || needsPairing ? (
        <Section>
          <Row icon="check" label={t('unit.protection')} chevron onPress={() => router.push('/health')} />
          {bleName ? <Row icon="delete" label={t('settings.forget')} destructive disabled={busy} onPress={() => setConfirm(true)} /> : <Row icon="bluetooth" label={t('settings.connectOther')} chevron onPress={() => router.push('/pair')} />}
          <Row icon="restart" label={t('unit.reset')} detail={t('unit.resetSub')} chevron onPress={() => setReset('reset')} />
        </Section>
      ) : null}
      {confirm ? (
        <ConfirmSheet title={t('unit.forgetTitle')} copy={t('unit.forgetCopy')} confirm={t('unit.forgetConfirm')} cancel={t('unit.keep')}
          destructive onConfirm={() => void forget()} onCancel={() => setConfirm(false)} />
      ) : null}
    </Page>
  );
}
