// E5, FR-SOS-2/3. Countdown length, crash detection and the ways to reach help.
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { AppState, View } from 'react-native';
import { useShallow } from 'zustand/react/shallow';

import SahiNative from '@modules/sahi-native';
import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Choice, Toggle } from '@/components/controls';
import { Row, Section } from '@/components/list';
import { Segmented } from '@/components/segmented';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { activeContacts } from '@/services/contact';
import { permission } from '@/services/permissions';
import { validCountdown } from '@/state/emergency-settings';
import { useSecure } from '@/state/secure';
import { useSettings, type CallTarget } from '@/state/settings';
import { spacing } from '@/theme';

import { EmergencyNumber } from './emergency-number';

/** Device Location and the lock-screen grant change outside the app, so both are re-read on return. */
function useDeviceChecks() {
  const read = () => ({
    locationOff: SahiNative?.locationOff?.() ?? false,
    overLock: SahiNative?.canUseFullScreen?.() ?? true,
  });
  const [checks, setChecks] = useState(read);
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => { if (state === 'active') setChecks(read()); });
    return () => sub.remove();
  }, []);
  return checks;
}

export function EmergencySection() {
  const t = useT();
  const s = useSettings(
    useShallow((x) => ({
      crash: x.crashDetection,
      alarm: x.crashAlarm,
      voice: x.voiceCheck,
      callTarget: x.callTarget,
      seconds: x.sosCountdownSeconds,
      number: x.emergencyNumber,
    })),
  );
  const set = useSettings((x) => x.set);
  const contactsUnavailable = useSecure((s) => s.contactsUnavailable);
  const saved = useSecure((x) => x.contacts);
  const contacts = activeContacts(saved).length;
  const { locationOff, overLock } = useDeviceChecks();
  const [confirmOff, setConfirmOff] = useState(false);

  const setVoice = async (v: boolean) => {
    if (v && (await permission('microphone', true)) !== 'granted') return;
    set({ voiceCheck: v });
  };

  return (
    <>
      {locationOff ? (
        <Section>
          <View accessibilityRole="alert" style={{ padding: spacing.gutter, gap: spacing.sm }}>
            <Text variant="headline">{t('emergency.locationOff')}</Text>
            <Text tone="secondary">{t('emergency.locationOffCopy')}</Text>
            <Button title={t('emergency.locationOn')} icon="location" onPress={() => SahiNative?.openLocationSettings()} />
          </View>
        </Section>
      ) : null}
      <Section>
        <View style={{ paddingHorizontal: spacing.gutter, paddingVertical: spacing.sm, gap: spacing.xs }}>
          <Text variant="headline" accessibilityRole="header">{t('emergency.countdown')}</Text>
          <Text tone="secondary">{t('emergency.countdownCopy')}</Text>
        </View>
        <Segmented label={t('emergency.time')} value={String(s.seconds)}
          options={[30, 45, 60].map((n) => ({ value: String(n), label: t('emergency.seconds', { n }) }))}
          onChange={(v) => { const n = Number(v); if (validCountdown(n)) set({ sosCountdownSeconds: n }); }} />
      </Section>
      <Section title={t('emergency.protection')}>
        <Row label={t('emergency.crash')} icon="crash" chevron detail={t(s.crash ? 'emergency.crashOn' : 'emergency.crashOff')}
          onPress={() => (s.crash ? setConfirmOff(true) : set({ crashDetection: true }))} />
        <Row label={t('emergency.contacts')} icon="person" chevron onPress={() => router.push('/contacts')}
          detail={contactsUnavailable ? t('health.contactsUnavailable') : contacts === 0 ? t('emergency.contactsNone') : contacts === 1 ? t('emergency.contactsOne') : t('emergency.contactsMany', { n: contacts })} />
        <Row label={t('emergency.call')} icon="call" chevron detail={t('emergency.callDetail', { n: s.number })} onPress={() => router.push('/sos/call')} />
        {overLock ? null : (
          <Row label={t('settings.lockScreen')} value={t('settings.lockScreenFix')} chevron onPress={() => SahiNative?.openFullScreenSettings()} />
        )}
      </Section>
      <Section title={t('emergency.during')} footer={t('settings.voiceCheckFooter')}>
        <Row label={t('settings.crashAlarm')} right={<Toggle label={t('settings.crashAlarm')} value={s.alarm} onChange={(v) => set({ crashAlarm: v })} />} />
        <Row
          label={t('settings.voiceCheck')}
          right={<Toggle label={t('settings.voiceCheck')} value={s.voice} disabled={!s.alarm} onChange={(v) => void setVoice(v)} />}
        />
        <Row
          label={t('settings.callTarget')}
          right={
            <Choice<CallTarget>
              label={t('settings.callTarget')}
              value={s.callTarget}
              options={[
                { value: 'contact', label: t('settings.call.contact') },
                { value: 'off', label: t('settings.call.off') },
              ]}
              onChange={(v) => set({ callTarget: v })}
            />
          }
        />
        <EmergencyNumber />
      </Section>
      {confirmOff ? (
        <ConfirmSheet title={t('emergency.offTitle')} copy={t('emergency.offCopy')} confirm={t('emergency.offConfirm')} cancel={t('emergency.keepOn')}
          onConfirm={() => { set({ crashDetection: false }); setConfirmOff(false); }} onCancel={() => setConfirmOff(false)} />
      ) : null}
    </>
  );
}
