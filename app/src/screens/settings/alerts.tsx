/** E4: what each kind of alert does on this phone, and how early the unit reminds (FR-ALT-4, 5). */
import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { BackHandler, View } from 'react-native';

import { Button } from '@/components/button';
import { Car, type Face } from '@/components/car';
import { Toggle } from '@/components/controls';
import { Scene, TitleCard } from '@/components/flow';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Segmented } from '@/components/segmented';
import { Text } from '@/components/text';
import { useNow } from '@/hooks/use-now';
import { useT, type StringKey } from '@/i18n';
import type { Sensitivity } from '@/pi/types';
import { gentleFinished } from '@/services/alert-policy';
import { presentAlert } from '@/services/alerts';
import { pi } from '@/services/pi';
import { useLive } from '@/state/live';
import { useSettings, type AlertCategory, type AlertPreference } from '@/state/settings';
import { spacing } from '@/theme';
import { Page } from './page';

const CATEGORIES: { key: AlertCategory; label: StringKey; face: Face }[] = [
  { key: 'distraction', label: 'alerts.distraction', face: 'away' },
  { key: 'drowsiness', label: 'alerts.drowsiness', face: 'drowsy' },
  { key: 'phone', label: 'alerts.phone', face: 'phone' },
  { key: 'drinking', label: 'alerts.drinking', face: 'drive' },
];

const SYNC: Record<'waiting' | 'saved' | 'unsupported' | 'failed', StringKey> = {
  waiting: 'alerts.waiting', saved: 'alerts.saved', unsupported: 'alerts.unsupported', failed: 'alerts.failed',
};

type Open = AlertCategory | 'gentle' | null;

function Switch({ label, value, onChange, disabled }: { label: StringKey; value: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  const t = useT();
  return <Row label={t(label)} disabled={disabled} right={<Toggle label={t(label)} value={value} onChange={onChange} disabled={disabled} />} />;
}

function Category({ category, onDone }: { category: (typeof CATEGORIES)[number]; onDone: () => void }) {
  const t = useT();
  const value = useSettings((s) => s.alerts[category.key]);
  const demo = useSettings((s) => s.demo);
  const sync = useLive((s) => s.sensitivitySync);
  const set = (patch: Partial<AlertPreference>) => {
    const { alerts, set: save } = useSettings.getState();
    save({ alerts: { ...alerts, [category.key]: { ...alerts[category.key], ...patch } } });
  };
  // No switches that would do nothing: the unit raises no drinking alert yet.
  if (category.key === 'drinking') {
    return (
      <>
        <Scene><Car face={category.face} height={150} /></Scene>
        <TitleCard title={t(category.label)} copy={t('alerts.noDrinking')}>
          <Button title={t('alerts.done')} onPress={onDone} />
        </TitleCard>
      </>
    );
  }
  return (
    <>
      <Scene><Car face={category.face} height={150} /></Scene>
      <TitleCard title={t(category.label)} copy={t('alerts.choose')} />
      <Section footer={demo ? undefined : t(SYNC[sync])}>
        <Segmented<Sensitivity>
          label={t('alerts.sensitivity')}
          value={value.sensitivity}
          options={(['low', 'normal', 'high'] as const).map((v) => ({ value: v, label: t(`alerts.${v}`) }))}
          onChange={(sensitivity) => set({ sensitivity })}
        />
      </Section>
      <Section footer={t(value.enabled ? 'alerts.maxAlways' : 'alerts.offNote')}>
        <Switch label="alerts.enabled" value={value.enabled} onChange={(enabled) => set({ enabled })} />
        <Switch label="alerts.sound" value={value.sound} disabled={!value.enabled} onChange={(sound) => set({ sound })} />
        <Switch label="alerts.vibration" value={value.vibration} disabled={!value.enabled} onChange={(vibration) => set({ vibration })} />
      </Section>
      <Card><Button title={t('alerts.done')} onPress={onDone} /></Card>
    </>
  );
}

function Gentle({ onDone }: { onDone: () => void }) {
  const t = useT();
  const now = useNow(60_000);
  const on = useSettings((s) => s.gentleStart);
  const finished = useSettings((s) => gentleFinished(s, now));
  return (
    <>
      <Scene><Car face="ok" height={150} /></Scene>
      <TitleCard title={t('alerts.gentle')} copy={t(finished ? 'alerts.gentleOver' : 'alerts.gentleCopy')} />
      {finished ? null : (
        <Section>
          <Switch label="alerts.gentleToggle" value={on} onChange={(gentleStart) => useSettings.getState().set({ gentleStart })} />
        </Section>
      )}
      <Card><Button title={t('alerts.done')} onPress={onDone} /></Card>
    </>
  );
}

/** Plays on the phone at once; the unit's part is claimed only after it answers. */
function TestAlert() {
  const t = useT();
  const online = useLive((s) => s.connection === 'online');
  const [result, setResult] = useState<StringKey | null>(null);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);
  const test = () => {
    const show = (key: StringKey) => { if (alive.current) setResult(key); };
    setResult(null);
    const phoneOnly = () => {
      presentAlert('repeated', { notify: false });
      show('alerts.testPhone');
    };
    if (!online) return phoneOnly();
    // The unit's alert comes back over the link and the alert engine plays it on the phone.
    pi().send('POST', '/test_alert', { pattern: 'repeated' }).then(() => show('alerts.testUnit'), phoneOnly);
  };
  return (
    <Card style={{ gap: spacing.sm }}>
      <Button title={t('alerts.test')} icon="notifications" variant="secondary" onPress={test} />
      {result ? <Text variant="caption" tone="secondary" accessibilityLiveRegion="polite">{t(result)}</Text> : null}
    </Card>
  );
}

export default function Alerts() {
  const t = useT();
  const now = useNow(60_000);
  const [open, setOpen] = useState<Open>(null);
  const alerts = useSettings((s) => s.alerts);
  const gentle = useSettings((s) => (gentleFinished(s, now) ? 'alerts.finished' : s.gentleStart ? 'alerts.on' : 'alerts.off'));
  useFocusEffect(
    useCallback(() => {
      if (!open) return;
      const sub = BackHandler.addEventListener('hardwareBackPress', () => { setOpen(null); return true; });
      return () => sub.remove();
    }, [open]),
  );

  const category = CATEGORIES.find((c) => c.key === open);
  if (category) return <Page title={t('settings.alerts')} onBack={() => setOpen(null)}><Category category={category} onDone={() => setOpen(null)} /></Page>;
  if (open === 'gentle') return <Page title={t('settings.alerts')} onBack={() => setOpen(null)}><Gentle onDone={() => setOpen(null)} /></Page>;
  return (
    <Page title={t('settings.alerts')}>
      <Card style={{ flexDirection: 'row', alignItems: 'center' }}>
        <View style={{ flex: 1, gap: spacing.xs }}>
          <Text variant="title" accessibilityRole="header">{t('alerts.title')}</Text>
          <Text tone="secondary">{t('alerts.titleSub')}</Text>
        </View>
        <Car face="away" height={84} />
      </Card>
      <Section title={t('alerts.categories')} footer={t('alerts.maxAlways')}>
        {CATEGORIES.map((c) => (
          <Row key={c.key} label={t(c.label)} value={t(c.key === 'drinking' ? 'alerts.notYet' : alerts[c.key].enabled ? `alerts.${alerts[c.key].sensitivity}` : 'alerts.off')} chevron onPress={() => setOpen(c.key)} />
        ))}
      </Section>
      <Section title={t('alerts.start')}>
        <Row label={t('alerts.gentle')} value={t(gentle)} chevron onPress={() => setOpen('gentle')} />
      </Section>
      <TestAlert />
    </Page>
  );
}
