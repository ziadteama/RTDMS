import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { useShallow } from 'zustand/react/shallow';

import SahiNative from '@modules/sahi-native';
import { Choice, Toggle } from '@/components/controls';
import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';
import { permission } from '@/services/permissions';
import { useSecure } from '@/state/secure';
import { useSettings, type CallTarget } from '@/state/settings';

import { EmergencyNumber } from './emergency-number';

export function EmergencySection() {
  const t = useT();
  const s = useSettings(
    useShallow((x) => ({
      crash: x.crashDetection,
      alarm: x.crashAlarm,
      voice: x.voiceCheck,
      callTarget: x.callTarget,
      ambulance: x.emergencyNumber,
    })),
  );
  const set = useSettings((x) => x.set);
  const contacts = useSecure((x) => x.contacts.length);
  // Android 14+ asks separately before an app may open over the lock screen.
  const [overLock] = useState(() => SahiNative?.canUseFullScreen() ?? true);

  // The switch shows what really happens: without the microphone there is no voice check.
  const [mic, setMic] = useState(false);
  useEffect(() => {
    void permission('microphone', false).then((p) => setMic(p === 'granted'));
  }, []);

  const setVoice = async (v: boolean) => {
    if (v) {
      const granted = (await permission('microphone', true)) === 'granted';
      setMic(granted);
      if (!granted) return;
    }
    set({ voiceCheck: v });
  };

  return (
    <>
      <Section title={t('settings.emergency')} footer={t('settings.crashFooter')}>
        <Row label={t('settings.contacts')} icon="person" value={String(contacts)} chevron onPress={() => router.push('/contacts')} />
        <Row
          label={t('settings.callTarget')}
          icon="call"
          right={
            <Choice<CallTarget>
              label={t('settings.callTarget')}
              value={s.callTarget}
              options={[
                { value: 'contact', label: t('settings.call.contact') },
                { value: 'ambulance', label: t('settings.call.ambulance', { n: s.ambulance }) },
                { value: 'off', label: t('settings.call.off') },
              ]}
              onChange={(v) => set({ callTarget: v })}
            />
          }
        />
        <EmergencyNumber />
        <Row label={t('settings.crash')} icon="crash" right={<Toggle label={t('settings.crash')} value={s.crash} onChange={(v) => set({ crashDetection: v })} />} />
      </Section>
      <Section footer={t('settings.voiceCheckFooter')}>
        <Row label={t('settings.crashAlarm')} right={<Toggle label={t('settings.crashAlarm')} value={s.alarm} onChange={(v) => set({ crashAlarm: v })} />} />
        <Row
          label={t('settings.voiceCheck')}
          right={<Toggle label={t('settings.voiceCheck')} value={s.voice && mic} disabled={!s.alarm} onChange={(v) => void setVoice(v)} />}
        />
        {overLock ? null : (
          <Row label={t('settings.lockScreen')} value={t('settings.lockScreenFix')} chevron onPress={() => SahiNative?.openFullScreenSettings()} />
        )}
      </Section>
    </>
  );
}
