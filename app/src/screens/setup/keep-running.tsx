import Constants from 'expo-constants';
import { ActivityAction, startActivityAsync } from 'expo-intent-launcher';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { AppState, Linking, Platform } from 'react-native';

import SahiNative from '@modules/sahi-native';
import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { PhoneSettings } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { useSettings } from '@/state/settings';

import { useSetupStep } from './progress';
import { SetupPage } from './setup-page';

/** realme, OPPO and OnePlus share ColorOS, with its own battery and auto-launch pages. */
function colorOs(): boolean {
  const c = Platform.constants as { Brand?: string; Manufacturer?: string };
  return /realme|oppo|oneplus/i.test(`${c.Brand ?? ''} ${c.Manufacturer ?? ''}`);
}

/** Android's own answer about battery optimisation; null when it cannot say. */
const unrestricted = (): boolean | null => SahiNative?.batteryUnrestricted?.() ?? null;

async function openPhoneSettings() {
  try {
    const id = Constants.expoConfig?.android?.package;
    await startActivityAsync(ActivityAction.APPLICATION_DETAILS_SETTINGS, { data: `package:${id}` });
  } catch {
    await Linking.openSettings();
  }
}

// FR-SET-2. Auto-launch cannot be read by any app: the driver confirms it, and the wording says so.
export default function KeepRunning() {
  const t = useT();
  const [done, setDone] = useState(false);
  const [battery, setBattery] = useState(unrestricted);
  const vendor = colorOs();
  const onboarded = useSettings((s) => s.onboarded);
  useSetupStep('/keep-running');
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') setBattery(unrestricted()); });
    return () => sub.remove();
  }, []);
  const report = battery === null ? null : t(battery ? 'phone.batteryOff' : 'phone.batteryOn');

  if (done) {
    return (
      <SetupPage step="keepRunning" progress={!onboarded} onBack={() => setDone(false)}>
        <Scene><PhoneSettings glyph="check" /></Scene>
        <TitleCard title={t('phone.doneTitle')} copy={t('phone.doneCopy')}>
          {battery === false && <Text accessibilityRole="alert">{report}</Text>}
          <Button
            title={t('onb.continue')}
            onPress={() => (useSettings.getState().onboarded ? router.back() : router.push('/connect'))}
          />
        </TitleCard>
      </SetupPage>
    );
  }
  return (
    <SetupPage
      step="keepRunning"
      progress={!onboarded}
      actions={
        <>
          <Button title={t('phone.confirm')} onPress={() => { setBattery(unrestricted()); setDone(true); }} />
          <Button title={t('phone.open')} variant="ghost" onPress={() => void openPhoneSettings()} />
        </>
      }
    >
      <Scene><PhoneSettings /></Scene>
      <TitleCard title={t('phone.title')} copy={t(vendor ? 'phone.copyColorOs' : 'phone.copy')} />
      <Section title={t('phone.list')} footer={report ?? undefined}>
        <Row label={t('phone.battery')} detail={t(vendor ? 'phone.batteryColorOs' : 'phone.batteryPath')} />
        <Row label={t('phone.autoLaunch')} detail={t(vendor ? 'phone.autoLaunchColorOs' : 'phone.autoLaunchPath')} />
      </Section>
    </SetupPage>
  );
}
