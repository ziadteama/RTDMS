import { CameraView, useCameraPermissions } from 'expo-camera';
import { ActivityAction, startActivityAsync } from 'expo-intent-launcher';
import { router } from 'expo-router';
import { useRef, useState, type ReactNode } from 'react';
import { Linking, Pressable, View } from 'react-native';

import { Button } from '@/components/button';
import { ContentState } from '@/components/content-state';
import { CountRing } from '@/components/count-ring';
import { CodeField } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { DashboardUnit, PairingLabel } from '@/components/illustrations';
import { Text } from '@/components/text';
import { setupDemo } from '@/demo/setup';
import { useNow } from '@/hooks/use-now';
import { useT, type StringKey } from '@/i18n';
import { normalizeSetupCode, parseUnitLabel, type UnitLabel } from '@/pi/pairing-code';
import { clearPairing } from '@/pi/pairing';
import { useSecure } from '@/state/secure';
import { DEFAULT_BASE_URL, useSettings } from '@/state/settings';
import { radius, useTheme } from '@/theme';

import { SetupPage } from './setup-page';
import { usePairing, WINDOW_S, type PairScreen } from './use-pairing';

type Art = Parameters<typeof DashboardUnit>[0]['mode'] | 'label';

/** One picture, one sentence, one clear action. */
const OUTCOMES = {
  'not-found': ['minus', 'pair.notFound', 'pair.notFoundCopy', 'common.retry', 'button'],
  'wrong-code': ['label', 'pair.wrongCode', 'pair.wrongCodeCopy', 'common.retry', 'code'],
  expired: ['clock', 'pair.expired', 'pair.expiredCopy', 'pair.startAgain', 'button'],
  locked: ['lock', 'pair.locked', 'pair.lockedCopy', 'pair.startAgain', 'button'],
  failed: ['failed', 'pair.failed', 'pair.failedCopy', 'common.retry', 'button'],
  reset: ['lock', 'pair.reset', 'pair.resetCopy', 'pair.startAgain', 'button'],
} as const satisfies Record<string, readonly [Art, StringKey, StringKey, StringKey, PairScreen]>;

function Countdown({ deadline }: { deadline: number }) {
  const { colors } = useTheme();
  const now = useNow(250);
  const left = Math.min(WINDOW_S, Math.max(0, Math.ceil((deadline - now) / 1000)));
  // The ring is restarted whenever the unit tells us its real time left.
  const [start] = useState(() => Math.max(0, Math.ceil((deadline - Date.now()) / 1000)));
  return <CountRing seconds={start} left={left} size={200} color={colors.text} />;
}

function Scanner({ onLabel }: { onLabel: (label: UnitLabel) => void }) {
  const t = useT();
  const { colors } = useTheme();
  const [permission, request] = useCameraPermissions();
  const [bad, setBad] = useState(false);
  const read = useRef(false);
  if (!permission?.granted) {
    const blocked = permission?.canAskAgain === false;
    return (
      <Scene>
        <PairingLabel />
        <Text align="center">{t('pair.cameraWhy')}</Text>
        <Button
          title={t(blocked ? 'onb.perm.openSettings' : 'pair.cameraAllow')}
          variant="secondary"
          onPress={() => void (blocked ? Linking.openSettings() : request())}
        />
      </Scene>
    );
  }
  return (
    <Scene>
      <View style={{ alignSelf: 'stretch', aspectRatio: 1.2, borderRadius: radius.md, overflow: 'hidden', backgroundColor: colors.surfaceRaised }}>
        <CameraView
          style={{ flex: 1 }}
          barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
          accessibilityLabel={t('pair.scanCamera')}
          onBarcodeScanned={({ data }) => {
            if (read.current) return;
            const label = parseUnitLabel(data, DEFAULT_BASE_URL);
            if (!label) return setBad(true);
            read.current = true;
            onLabel(label);
          }}
        />
      </View>
      {bad && <Text align="center" accessibilityRole="alert">{t('pair.badQr')}</Text>}
    </Scene>
  );
}

/** FR-UNT-1, FR-UNT-5. `progress` is off when pairing again from Settings. */
export function Pair({ onDone, progress = true }: { onDone: () => void; progress?: boolean }) {
  const t = useT();
  const onboarded = useSettings((s) => s.onboarded);
  const demo = useSettings((s) => s.demo);
  const hasSecret = useSecure((s) => !!s.piToken);
  const hasName = useSettings((s) => !!s.bleName);
  // Pairing again from Settings starts at the button, even with a unit already paired.
  const { screen, unit, deadline, search, claim, go } = usePairing(!onboarded && ((hasName && hasSecret) || demo));
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState(false);
  const taps = useRef(0);

  const submit = () => {
    const setup = normalizeSetupCode(code);
    setCodeError(!setup);
    if (setup) void claim({ code: setup, ssid: null, baseUrl: DEFAULT_BASE_URL, bleName: null });
  };

  const page = (art: ReactNode, title: StringKey, copy: StringKey, children?: ReactNode, back?: PairScreen) => (
    <SetupPage step="pair" progress={progress} onBack={back ? () => go(back) : undefined}>
      {art}
      <TitleCard title={t(title)} copy={t(copy)}>{children}</TitleCard>
    </SetupPage>
  );
  const picture = (mode: Art) => <Scene>{mode === 'label' ? <PairingLabel /> : <DashboardUnit mode={mode} />}</Scene>;

  switch (screen) {
    case 'button':
      return page(
        // For the team, like the version taps that open Diagnostics: seven taps run setup on demo data.
        <Pressable accessible={false} testID="pair-art" onPress={() => {
          if (++taps.current < 7) return;
          useSettings.getState().set({ demo: true });
          go(setupDemo.pairing);
        }}>
          {picture('button')}
        </Pressable>,
        'pair.button', 'pair.buttonCopy',
        <Button title={t('pair.pressed')} onPress={() => void search()} />,
      );
    case 'searching':
      return page(
        <Scene><Countdown key={deadline} deadline={deadline} /></Scene>,
        unit ? 'pair.found' : 'pair.searching', 'pair.searchingCopy',
        <>
          <Button title={t('pair.scan')} disabled={!unit} onPress={() => go('scan')} />
          <Button title={t('pair.type')} variant="secondary" disabled={!unit} onPress={() => go('code')} />
          <Button title={t('pair.cantFind')} variant="ghost" onPress={() => go('not-found')} />
        </>,
        'button',
      );
    case 'scan':
      return page(<Scanner onLabel={(label) => void claim(label)} />, 'pair.scanTitle', 'pair.scanCopy',
        <Button title={t('pair.typeInstead')} variant="secondary" onPress={() => go('code')} />, 'searching');
    case 'code':
      return page(picture('label'), 'pair.codeTitle', 'pair.codeCopy',
        <>
          <CodeField
            numeric={false}
            label={t('pair.codeLabel')}
            placeholder={t('pair.codeHint')}
            value={code}
            maxLength={19}
            error={codeError ? t('pair.codeBad') : null}
            onChangeText={(v) => { setCode(v); setCodeError(false); }}
          />
          <Button title={t('pair.submit')} onPress={submit} />
          <Button title={t('pair.scanInstead')} variant="secondary" onPress={() => go('scan')} />
        </>, 'searching');
    case 'claiming':
      return (
        <SetupPage step="pair" progress={progress}>
          <ContentState state="loading" title={t('pair.claiming')} />
        </SetupPage>
      );
    case 'paired':
      return page(picture('check'), 'pair.paired', demo ? 'pair.demo' : 'pair.pairedCopy',
        <Button title={t('pair.calibrate')} onPress={onDone} />);
    case 'bluetooth-off':
      return page(picture('bluetooth'), 'pair.btOff', 'pair.btOffCopy',
        <Button
          title={t('pair.btSettings')}
          onPress={() => {
            void startActivityAsync(ActivityAction.BLUETOOTH_SETTINGS).catch(() => Linking.openSettings()).then(() => go('button'));
          }}
        />, 'button');
    case 'bluetooth-blocked':
      return page(picture('bluetooth'), 'pair.btBlocked', 'onb.perm.bluetoothBlocked',
        <Button title={t('onb.perm.openSettings')} onPress={() => { go('button'); void Linking.openSettings(); }} />, 'button');
    case 'owned':
      return page(picture('lock'), 'pair.owned', 'pair.ownedCopy',
        <Button title={t('pair.resetOwnership')} onPress={() => { clearPairing(); go('reset'); }} />, 'button');
    case 'update':
      // The update screen needs a finished setup; during setup the unit is updated first.
      return page(picture('update'), 'pair.update', 'pair.updateCopy',
        onboarded
          ? <Button title={t('pair.viewUpdate')} onPress={() => router.push('/settings/update')} />
          : <Button title={t('common.retry')} onPress={() => go('button')} />, 'button');
    default: {
      const [art, title, copy, action, next] = OUTCOMES[screen];
      return page(picture(art), title, copy, <Button title={t(action)} onPress={() => { setCode(''); go(next); }} />);
    }
  }
}
