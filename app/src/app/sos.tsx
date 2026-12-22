import * as Haptics from 'expo-haptics';
import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { BackHandler, ScrollView, useWindowDimensions, View } from 'react-native';

import { Button } from '@/components/button';
import { CountRing } from '@/components/count-ring';
import { Icon } from '@/components/icon';
import { Card, CarStage, PanelStatusBar, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { startCrashAlarm } from '@/services/crash-alarm';
import { announceCountdown, cancelCall, control, optionalCall, sentCount, type CallProgressState } from '@/services/emergency';
import { permission } from '@/services/permissions';
import { snapshots, watchSos } from '@/services/sos-controller';
import type { SosContact } from '@modules/sahi-native';
import { useSettings } from '@/state/settings';
import { CAR_INK, radius, spacing, touch, useTheme } from '@/theme';

function formatSmsStatus(status: SosContact['state'], t: (key: StringKey) => string): string {
  if (status === 'QUEUED' || status === 'SUBMITTING') return t('sos.status.waiting');
  if (status === 'DELIVERED') return t('sos.status.delivered');
  if (status === 'FAILED') return t('sos.status.failed');
  return t(status === 'SENT' ? 'sos.status.sent' : 'sos.status.unknown');
}

/** Opened from the notification after a cold start there is no screen to go back to. */
const leave = () => (router.canGoBack() ? router.back() : router.replace('/'));

export default function Sos() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { width, height } = useWindowDimensions();
  const { incident } = useLocalSearchParams<{ incident: string }>();
  const read = () => {
    const rows = snapshots();
    return incident ? rows.find(s => s.id === Number(incident)) : rows[rows.length - 1];
  };
  const [row, setRow] = useState(read);
  const kind = row?.kind ?? 'manual';
  const total = row ? (row.deadline - row.trigger) / 1000 : 0;
  const left = Math.min(total, Math.max(0, Math.ceil((row?.remaining ?? 0) / 1000)));
  const counting = row?.stage === 'COUNTDOWN' || !!row?.decision;
  const smsSent = row ? sentCount(row) : 0;
  const channels = row?.contacts ?? [];
  const demoRun = row?.demo;
  const [callState, setCallState] = useState<CallProgressState>('none');
  const [callNumber, setCallNumber] = useState('');
  // Siren, strobe and the voice check for a crash or an unresponsive driver, not a manual SOS.
  const alarm = useSettings((s) => s.crashAlarm) && kind !== 'manual' && !row?.decision;
  const leftRef = useRef(total);
  useEffect(() => {
    leftRef.current = left;
  }, [left]);
  const hasContacts = channels.length > 0 || smsSent > 0 || row?.archivedUnknown;
  const emergencyNumber = useSettings((s) => s.emergencyNumber);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => sub.remove();
  }, []);

  const refresh = useEffectEvent(() => {
    const next = read();
    if (next?.stage === 'COUNTDOWN' && !next.decision && Math.ceil(next.remaining / 1000) < left) {
      if (process.env.EXPO_OS !== 'web') void Haptics.impactAsync(left <= 10 ? Haptics.ImpactFeedbackStyle.Heavy : Haptics.ImpactFeedbackStyle.Medium);
      if (!alarm && left === 11) announceCountdown(10);
    }
    setRow(next);
  });
  useEffect(() => {
    const initial = setTimeout(refresh, 0);
    const stop = watchSos(refresh);
    const timer = counting && !row?.decision ? setInterval(refresh, 250) : undefined;
    return () => { clearTimeout(initial); clearInterval(timer); stop(); };
  }, [incident, counting, row?.decision]);

  const announce = useEffectEvent(() => {
    if (counting && !alarm && !row?.decision) announceCountdown(left);
  });
  useEffect(() => { announce(); }, [row?.uuid]);
  useEffect(() => {
    if (row?.stage === 'DISPATCHED') void optionalCall(row, (state, number) => {
      setCallState(state);
      setCallNumber(number);
    });
  }, [row]);

  const send = () => { if (row) control(row.uuid, false); };
  const ok = () => {
    if (row && control(row.uuid, true)?.stage === 'CANCELLED') leave();
  };
  const onVoiceOk = useEffectEvent(() => { if (counting && !row?.decision) ok(); });

  useEffect(() => {
    if (!alarm || !counting) return;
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
  }, [alarm, counting, row?.uuid]);

  if (!row || row.stage === 'CANCELLED') return <Button title={t('sos.close')} onPress={leave} />;
  const title = kind === 'crash' ? t('sos.crash') : kind === 'unresponsive' ? t('sos.unresponsive') : t('sos.manualTitle');
  // Say "help requested" only once a channel took a message; a failed or empty SOS must not look like help is coming.
  const reached = smsSent > 0;
  const failed = !reached && channels.length > 0 && channels.every((c) => c.state === 'FAILED');
  const unknown = !reached && (row.archivedUnknown || channels.some(c => c.state === 'UNKNOWN'));
  const result = demoRun
    ? [t('sos.demoDone'), t('sos.demoNote')]
    : !hasContacts
      ? [t('sos.nobodyDone'), t('sos.nobodyDoneSub', { n: emergencyNumber })]
      : unknown ? [t('incident.outcome.unknown'), t('sos.failedSub', { n: emergencyNumber })]
      : failed
        ? [t('sos.failedTitle'), t('sos.failedSub', { n: emergencyNumber })]
        : !reached
          ? [t('sos.sending'), t('sos.waitingSub')]
          : [t('sos.done'), smsSent === 1 ? t('sos.smsSentSingle') : t('sos.smsSentPlural', { n: smsSent })];
  const red = counting || (!demoRun && (!hasContacts || failed || unknown));
  const fill = red ? colors.panel.sos : colors.panel.calm;
  const ring = Math.min(240, width * 0.62, height * 0.32);

  return (
    <View style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + spacing.xs }} accessibilityViewIsModal>
      <PanelStatusBar dark={!red && scheme === 'light'} />
      <View style={{ flex: 1, minHeight: ring + insets.top, backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top, alignItems: 'center', justifyContent: 'center' }}>
        {counting ? (
          <CountRing seconds={total} left={left} size={ring} color={fill.fg} />
        ) : (
          <CarStage face={red ? 'max' : 'ok'} tyre={red ? CAR_INK : undefined} style={{ flex: 1, alignSelf: 'stretch', margin: spacing.lg }} />
        )}
      </View>
      {counting ? (
        <Card>
          <View style={{ gap: spacing.sm }}>
            <Text variant="title" accessibilityRole="header">
              {title}
            </Text>
            <Text tone="secondary">{t(row.decision ? 'sos.late' : hasContacts ? 'sos.atZero' : 'sos.nobody')}{row.limited ? ' ' + t('sos.limited') : ''}</Text>
          </View>
          <View style={{ gap: spacing.xs }}>
            <Button title={t('sos.ok')} size="xl" variant="primary" onPress={ok} />
            <Button title={t('sos.sendNow')} variant="ghost" onPress={send} />
          </View>
        </Card>
      ) : null}
      {!counting ? (
        <View style={{ flexShrink: 1, backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', overflow: 'hidden' }}>
          <ScrollView contentContainerStyle={{ padding: spacing.gutter, gap: spacing.lg }} showsVerticalScrollIndicator={false}>
            <View style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
              <Text variant="title" accessibilityRole="header">
                {result[0]}
              </Text>
              <Text tone="secondary">{result[1]}</Text>
            </View>
            {callState === 'waiting' ? (
              <View style={{ gap: spacing.md }}>
                <Text tone="secondary">{t('sos.callDelay', { n: callNumber })}</Text>
                <Button
                  title={t('sos.cancelCall')}
                  variant="destructive"
                  size="lg"
                  onPress={() => {
                    cancelCall(row.id);
                    setCallState('cancelled');
                  }}
                />
              </View>
            ) : null}
            {callState === 'starting' || callState === 'calling' || callState === 'failed' || callState === 'cancelled' ? (
              <Text tone="secondary" accessibilityLiveRegion="assertive">
                {callState === 'starting'
                  ? t('sos.callStarting', { n: callNumber })
                  : callState === 'calling'
                  ? t('sos.callDialed', { n: callNumber })
                  : callState === 'failed'
                  ? t('sos.callFailed')
                  : t('sos.callCancelled')}
              </Text>
            ) : null}
            {channels.map((c) => (
              <View key={c.id} accessible style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: touch.min }}>
                <View style={{ flex: 1, gap: spacing.xxs }}>
                  <Text>{c.name}</Text>
                  <Text variant="caption" tone="secondary">
                    {`${t('sos.sms')}: ${formatSmsStatus(c.state, t)}`}
                  </Text>
                </View>
                {c.state === 'SENT' || c.state === 'DELIVERED' ? <Icon name="check" color={colors.alert.none} /> : null}
              </View>
            ))}
            <Button title={t('sos.close')} size="lg" onPress={() => leave()} />
          </ScrollView>
        </View>
      ) : null}
    </View>
  );
}
