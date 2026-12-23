// C1 and C5 "countdown resumed". FR-SOS-1/2. The deadline lives in the SOS engine; this
// screen shows it, sounds the alarm and offers the way out.
import * as Haptics from 'expo-haptics';
import { Redirect, router, useIsFocused } from 'expo-router';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { BackHandler, ScrollView, useWindowDimensions, View } from 'react-native';
import SahiNative, { type SosSnapshot } from '@modules/sahi-native';

import { Button } from '@/components/button';
import { CountRing } from '@/components/count-ring';
import { PanelStatusBar, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { startCrashAlarm } from '@/services/crash-alarm';
import { announceCountdown, control, startedHere } from '@/services/emergency';
import { permission } from '@/services/permissions';
import { useSettings } from '@/state/settings';
import { radius, spacing, useTheme } from '@/theme';

import { leave, useSos } from './use-sos';

export default function Countdown() {
  const t = useT();
  const row = useSos();
  if (!row || row.stage === 'CANCELLED') return <Button title={t('sos.close')} onPress={leave} />;
  if (row.stage !== 'COUNTDOWN' && !row.decision) {
    return <Redirect href={{ pathname: '/sos/delivery', params: { incident: String(row.id) } }} />;
  }
  return <Counting key={row.uuid} row={row} />;
}

function Counting({ row }: { row: SosSnapshot }) {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  const { width, height } = useWindowDimensions();
  const focused = useIsFocused();
  const total = (row.deadline - row.trigger) / 1000;
  const left = Math.min(total, Math.max(0, Math.ceil(row.remaining / 1000)));
  // The ring drains from where this screen joined the countdown.
  const [ringSeconds] = useState(left);
  const manual = row.kind === 'manual';
  // Siren, strobe and the voice check for a crash or an unresponsive driver, not a manual SOS.
  const alarm = useSettings((s) => s.crashAlarm) && !manual && !row.decision;
  const nobody = row.contacts.length === 0;
  // At zero (or "Send now") without any location, the engine waits up to 5 s for one.
  const locating = left === 0 && !row.decision && !nobody;
  const title = t(row.kind === 'crash' ? 'sos.crash' : row.kind === 'unresponsive' ? 'sos.unresponsive' : 'sos.manualTitle');
  const leftRef = useRef(left);
  const cancelled = useRef(false);

  useEffect(() => {
    if (!focused) return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => sub.remove();
  }, [focused]);

  const tick = useEffectEvent(() => {
    if (row.decision) return;
    if (process.env.EXPO_OS !== 'web') void Haptics.impactAsync(left <= 10 ? Haptics.ImpactFeedbackStyle.Heavy : Haptics.ImpactFeedbackStyle.Medium);
    if (!alarm && left === 10 && total > 10) announceCountdown(10);
  });
  useEffect(() => {
    leftRef.current = left;
    tick();
  }, [left]);

  const announce = useEffectEvent(() => { if (!alarm && !row.decision) announceCountdown(left); });
  useEffect(() => { announce(); }, []);

  const ok = () => {
    if (cancelled.current || control(row.uuid, true)?.stage !== 'CANCELLED') return;
    cancelled.current = true;
    leave();
  };
  const onVoiceOk = useEffectEvent(() => { if (!row.decision) ok(); });

  useEffect(() => {
    if (!alarm) return;
    let stop = () => {};
    let gone = false;
    void (async () => {
      const voiceCheck = useSettings.getState().voiceCheck && (await permission('microphone', false)) === 'granted';
      if (gone) return;
      stop = startCrashAlarm({ voiceCheck, secondsLeft: () => leftRef.current, onOk: onVoiceOk });
    })();
    return () => {
      gone = true;
      stop();
    };
  }, [alarm]);

  // Every countdown, alarm or not, stays readable and cancellable without unlocking.
  useEffect(() => {
    SahiNative?.setShowOverLock?.(true);
    return () => SahiNative?.setShowOverLock?.(false);
  }, [alarm]);

  const notes = [
    row.limited ? t('sos.limited') : null,
    row.locationOff && !nobody ? t('sos.locationOff') : null,
    !manual && !startedHere(row.uuid) && !row.demo ? t('sos.resumed') : null,
  ].filter(Boolean);
  const ring = Math.min(224, width * 0.62, height * 0.3);
  const fill = colors.panel.sos;

  return (
    <View accessibilityViewIsModal style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + spacing.xs }}>
      <PanelStatusBar dark={false} />
      <View style={{ flexGrow: 1, flexBasis: 0, minHeight: ring + insets.top, backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top, alignItems: 'center', justifyContent: 'center' }}>
        <CountRing seconds={ringSeconds} left={left} size={ring} color={fill.fg} />
      </View>
      {/* Scrolls when a large system font leaves no room, so "I'm OK" is never pushed away. */}
      <ScrollView keyboardShouldPersistTaps="always" style={{ flexGrow: 0, flexShrink: 1, backgroundColor: colors.surface, borderRadius: radius.lg }}
        contentContainerStyle={{ padding: spacing.gutter, gap: spacing.lg }}>
        <View style={{ gap: spacing.xs }}>
          <Text variant="title" accessibilityRole="header">{title}</Text>
          <Text tone="secondary">{t(row.decision ? 'sos.late' : row.contactsUnavailable ? 'sos.contactsUnavailable' : nobody ? 'sos.nobody' : locating ? 'sos.locating' : 'sos.atZero')}</Text>
        </View>
        <View style={{ gap: spacing.sm }}>
          <Button title={t('sos.ok')} size="xl" onPressIn={ok} onPress={ok} />
          {nobody
            ? <Button title={t('sos.callHelp')} variant="ghost" size="lg" onPress={() => router.push('/sos/call')} />
            : locating ? null : <Button title={t('sos.sendNow')} variant="ghost" size="lg" onPress={() => control(row.uuid, false)} />}
          {notes.map((note) => <Text key={note} variant="caption" tone="secondary" accessibilityRole="alert">{note}</Text>)}
        </View>
      </ScrollView>
    </View>
  );
}
