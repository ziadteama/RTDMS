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
import { announceCountdown, cancelSos, runEmergency } from '@/services/emergency';
import type { ChannelStatus } from '@/services/relay/types';
import type { ContactChannelState } from '@/services/sos-channels';
import { isWatchAckFresh } from '@/services/watch-ack-cancel';
import { db } from '@/state/db';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { CAR_INK, radius, spacing, touch, useTheme } from '@/theme';

type Phase = { kind: 'countdown' } | { kind: 'active' } | { kind: 'cancelled' };
type TFn = (key: StringKey, params?: Record<string, string | number>) => string;

function formatWhatsappStatus(status: ChannelStatus, t: TFn): string {
  if (status === 'queued') return t('sos.status.waiting');
  if (status === 'unknown') return t('sos.status.no_data');
  return t(`sos.status.${status}`);
}

function formatSmsStatus(status: ChannelStatus, t: TFn): string {
  if (status === 'queued') return t('sos.status.waiting');
  if (status === 'delivered') return t('sos.status.delivered');
  if (status === 'failed') return t('sos.status.failed');
  return t('sos.status.sent');
}

const isOut = (s: ChannelStatus) => s === 'sent' || s === 'delivered' || s === 'read';

/** Opened from the notification after a cold start there is no screen to go back to. */
const leave = () => (router.canGoBack() ? router.back() : router.replace('/'));

export default function Sos() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { width, height } = useWindowDimensions();
  const { incident } = useLocalSearchParams<{ incident: string }>();
  const id = Number(incident);
  const kind = db.getIncident(id)?.kind ?? 'manual';
  const countdown = useSettings((s) => s.sosCountdownSeconds);
  const total = kind === 'manual' ? 10 : countdown;
  const [left, setLeft] = useState<number>(total);
  const [phase, setPhase] = useState<Phase>({ kind: 'countdown' });
  const [smsSent, setSmsSent] = useState<number>(0);
  const [channels, setChannels] = useState<ContactChannelState[]>([]);
  const [demoRun, setDemoRun] = useState(false);
  const fired = useRef(false);
  const hasContacts = useSecure((s) => s.contacts.length > 0);
  const emergencyNumber = useSettings((s) => s.emergencyNumber);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => sub.remove();
  }, []);

  useEffect(() => {
    announceCountdown(total);
  }, [total]);

  const send = () => {
    if (fired.current) return;
    fired.current = true;
    setPhase({ kind: 'active' });
    void runEmergency(id, (_step, info) => {
      if (info.demo) setDemoRun(true);
      if (info.contacts) setChannels(info.contacts);
      if (info.sent !== undefined) setSmsSent(info.sent);
    });
  };

  const expire = useEffectEvent(() => send());
  const tick = useEffectEvent(() => {
    setLeft((s) => s - 1);
    if (process.env.EXPO_OS !== 'web') void Haptics.impactAsync(left <= 10 ? Haptics.ImpactFeedbackStyle.Heavy : Haptics.ImpactFeedbackStyle.Medium);
    if (left - 1 === 10) announceCountdown(10);
  });

  useEffect(() => {
    if (phase.kind !== 'countdown') return;
    if (left <= 0) {
      expire();
      return;
    }
    const timer = setTimeout(tick, 1000);
    return () => clearTimeout(timer);
  }, [left, phase.kind]);

  const ok = () => {
    cancelSos(id);
    setPhase({ kind: 'cancelled' });
    leave();
  };

  const onWatchAck = useEffectEvent(() => {
    if (phase.kind === 'countdown') ok();
  });

  useEffect(() => {
    const unsub = useLive.subscribe((s) => {
      if (isWatchAckFresh(s.physio?.ack_age_s)) onWatchAck();
    });
    if (isWatchAckFresh(useLive.getState().physio?.ack_age_s)) onWatchAck();
    return unsub;
  }, []);

  const counting = phase.kind === 'countdown';
  const title = kind === 'crash' ? t('sos.crash') : kind === 'unresponsive' ? t('sos.unresponsive') : t('sos.manualTitle');
  // Say "help requested" only once a channel took a message; a failed or empty SOS must not look like help is coming.
  const reached = smsSent > 0 || channels.some((c) => isOut(c.whatsapp) || isOut(c.sms));
  const failed = !reached && channels.length > 0 && channels.every((c) => c.sms === 'failed' && c.whatsapp !== 'queued');
  const result = demoRun
    ? [t('sos.demoDone'), t('sos.demoNote')]
    : !hasContacts
      ? [t('sos.nobodyDone'), t('sos.nobodyDoneSub', { n: emergencyNumber })]
      : failed
        ? [t('sos.failedTitle'), t('sos.failedSub', { n: emergencyNumber })]
        : !reached
          ? [t('sos.sending'), t('sos.waitingSub')]
          : [t('sos.done'), smsSent === 0 ? t('sos.waitingSub') : smsSent === 1 ? t('sos.smsSentSingle') : t('sos.smsSentPlural', { n: smsSent })];
  const red = counting || (!demoRun && (!hasContacts || failed));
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
            <Text tone="secondary">{t(hasContacts ? 'sos.atZero' : 'sos.nobody')}</Text>
          </View>
          <View style={{ gap: spacing.xs }}>
            <Button title={t('sos.ok')} size="xl" variant="primary" onPress={ok} />
            <Button title={t('sos.sendNow')} variant="ghost" onPress={send} />
          </View>
        </Card>
      ) : null}
      {phase.kind === 'active' ? (
        <View style={{ flexShrink: 1, backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', overflow: 'hidden' }}>
          <ScrollView contentContainerStyle={{ padding: spacing.gutter, gap: spacing.lg }} showsVerticalScrollIndicator={false}>
            <View style={{ gap: spacing.sm }} accessibilityLiveRegion="polite">
              <Text variant="title" accessibilityRole="header">
                {result[0]}
              </Text>
              <Text tone="secondary">{result[1]}</Text>
            </View>
            {channels.map((c) => (
              <View key={c.id} accessible style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: touch.min }}>
                <View style={{ flex: 1, gap: spacing.xxs }}>
                  <Text>{c.name}</Text>
                  <Text variant="caption" tone="secondary">
                    {`${t('sos.whatsapp')}: ${formatWhatsappStatus(c.whatsapp, t)} · ${t('sos.sms')}: ${formatSmsStatus(c.sms, t)}`}
                  </Text>
                </View>
                {isOut(c.whatsapp) || isOut(c.sms) ? <Icon name="check" color={colors.alert.none} /> : null}
              </View>
            ))}
            <Button title={t('sos.close')} size="lg" onPress={() => leave()} />
          </ScrollView>
        </View>
      ) : null}
    </View>
  );
}
