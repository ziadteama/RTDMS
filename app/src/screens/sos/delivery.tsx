// C2, FR-SOS-5, FR-CON-4/6: one card per contact, each channel with its own evidence.
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { View } from 'react-native';
import SahiNative, { type SosContact, type SosSnapshot } from '@modules/sahi-native';

import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { DeliveryRow, type Delivery } from '@/components/delivery-row';
import { GuidedPage } from '@/components/flow';
import { Row } from '@/components/list';
import { Card, PanelStatusBar } from '@/components/panel';
import { Text } from '@/components/text';
import { useSosDemo } from '@/demo/sos';
import { useT } from '@/i18n';
import { cancelCall, optionalCall, retryContact, sendAllClear, sentCount, type CallProgressState } from '@/services/emergency';
import { relay } from '@/services/relay/client';
import { acknowledgement, contactDelivery, useCloud } from '@/services/sos-cloud';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { radius, spacing, useTheme } from '@/theme';
import { formatTime } from '@/utils/format';

import { leave, useSos } from './use-sos';

type Entry = { contact: SosContact; channels: Delivery[]; ack: ReturnType<typeof acknowledgement>; optedOut: boolean };

export default function DeliveryScreen() {
  const t = useT();
  const row = useSos();
  return row && row.stage !== 'CANCELLED'
    ? <Result key={row.uuid} row={row} />
    : <GuidedPage title={t('sos.page.emergency')} onBack={leave}>
      <Card><Button title={t('sos.close')} onPress={leave} /></Card>
    </GuidedPage>;
}

const is = (state: Delivery['state'], ...states: NonNullable<Delivery['state']>[]) => state !== null && states.includes(state);

function headline(row: SosSnapshot, entries: Entry[], number: string, t: ReturnType<typeof useT>): [string, string] {
  if (row.demo) return [t('sos.demoDone'), t('sos.demoNote')];
  if (row.contactsUnavailable) return [t('sos.nobodyDone'), t('sos.contactsUnavailable')];
  if (!entries.length) {
    return sentCount(row) || row.archivedUnknown
      ? [sentCount(row) ? t('sos.done') : t('sos.unknownTitle'), t('sos.purgedSub')]
      : [t('sos.nobodyDone'), t('sos.nobodyDoneSub', { n: number })];
  }
  if (row.cleared) return [t('sos.done'), t('sos.clearedSub')];
  const acted = entries.find((e) => e.ack && e.ack.kind !== 'seen') ?? entries.find((e) => e.ack);
  if (acted?.ack) {
    const name = { name: acted.contact.name };
    return acted.ack.kind === 'seen'
      ? [t('sos.seen', name), t('sos.seenSub', name)]
      : [t('sos.onIt', name), t('sos.onItSub', name)];
  }
  // A text from either path counts; app alerts alone never do.
  const texts = entries.map((e) => e.channels.filter((c) => c.channel !== 'push'));
  const reached = texts.filter((c) => c.some((d) => is(d.state, 'SENT', 'DELIVERED'))).length;
  const failed = texts.filter((c) => c.every((d) => is(d.state, 'FAILED', 'NOT_NEEDED'))).length;
  if (failed === entries.length) return [t('sos.failedTitle'), t('sos.failedSub', { n: number })];
  if (failed) return [failed === 1 ? t('sos.oneNotReached') : t('sos.manyNotReached', { n: failed }), t('sos.notReachedSub')];
  if (!reached && entries.some((e) => e.contact.noSignal)) return [t('sos.queuedTitle'), t('sos.queuedSub')];
  if (entries.some((e) => is(e.contact.state, 'QUEUED', 'SUBMITTING'))) return [t('sos.sending'), t('sos.sendingSub')];
  if (!reached) return [t('sos.unknownTitle'), t('sos.unknownSub')];
  const optedOut = entries.find((e) => e.optedOut);
  return [t('sos.done'), optedOut ? t('sos.stillText', { name: optedOut.contact.name }) : t('sos.doneSub')];
}

function Result({ row }: { row: SosSnapshot }) {
  const t = useT();
  const { colors } = useTheme();
  const number = useSettings((s) => s.emergencyNumber);
  const saved = useSecure((s) => s.contacts);
  const job = useCloud((s) => s.jobs.find((j) => j.uuid === row.uuid));
  const demo = useSosDemo();
  const cloud = relay.configured();
  const [confirm, setConfirm] = useState(false);
  const [call, setCall] = useState<{ state: CallProgressState; number: string }>({ state: 'none', number: '' });

  useEffect(() => {
    if (row.stage === 'DISPATCHED') void optionalCall(row, (state, to) => setCall({ state, number: to }));
  }, [row]);

  const entries: Entry[] = row.contacts.map((contact) => {
    const optedOut = saved.some((c) => c.id === contact.id && c.relayStatus === 'opted_out');
    return {
      contact, optedOut,
      channels: row.demo && demo ? demo : contactDelivery({ row, contact, job, cloud, optedOut }),
      ack: row.demo ? null : acknowledgement(job, contact, row.contacts),
    };
  });
  const [title, copy] = headline(row, entries, number, t);
  const fill = colors.panel.sos;
  const allClear = () => {
    setConfirm(false);
    if (sendAllClear(row.uuid)) router.push('/sos/all-clear');
  };
  const canClear = !row.cleared && row.contacts.length > 0;

  return (
    <>
      <PanelStatusBar dark={false} />
      <GuidedPage title={t('sos.page.emergency')} onBack={leave} actions={<>
        {canClear ? <Button title={t('sos.okNow')} size="xl" onPress={() => setConfirm(true)} /> : null}
        {row.cleared ? <Button title={t('sos.viewClear')} size="xl" onPress={() => router.push('/sos/all-clear')} /> : null}
        <Button title={t('sos.callHelp')} icon="call" variant="secondary" size="lg" onPress={() => router.push('/sos/call')} />
      </>}>
        <View accessibilityLiveRegion="polite" style={{ backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', padding: spacing.gutter, gap: spacing.xs }}>
          <Text variant="title" color={fill.fg} accessibilityRole="header">{title}</Text>
          <Text color={fill.fg2}>{copy}</Text>
        </View>
        {call.state !== 'none' ? (
          <Card>
            <Text tone="secondary" accessibilityLiveRegion="assertive">
              {t(call.state === 'waiting' ? 'sos.callDelay' : call.state === 'starting' ? 'sos.callStarting'
                : call.state === 'calling' ? 'sos.callDialed' : call.state === 'failed' ? 'sos.callFailed' : 'sos.callCancelled', { n: call.number })}
            </Text>
            {call.state === 'waiting' ? (
              <Button title={t('sos.cancelCall')} variant="destructive" size="lg"
                onPress={() => { cancelCall(row.id); setCall({ ...call, state: 'cancelled' }); }} />
            ) : null}
          </Card>
        ) : null}
        {entries.map(({ contact, channels, ack }) => (
          <Card key={contact.id} style={{ gap: spacing.xxs, paddingVertical: spacing.xs, paddingHorizontal: spacing.gutter }}>
            <DeliveryRow name={contact.name} phone={contact.phone} channels={channels} />
            {channels.some((c) => c.channel !== 'push' && c.state === 'SENT')
              ? <Text variant="caption" tone="secondary">{t('sos.noReport')}</Text> : null}
            {ack ? <Row icon="person" label={t('sos.ackBy', { name: contact.name })} value={formatTime(Date.parse(ack.at))} /> : null}
            {SahiNative && !row.demo && !row.cleared && !contact.confirmed && contact.state === 'FAILED'
              ? <Button title={t('sos.retryFor', { name: contact.name })} variant="ghost" color={colors.alert.continuous}
                onPress={() => retryContact(row.uuid, contact.id)} /> : null}
          </Card>
        ))}
        {!cloud && !row.demo && entries.length ? <Card><Text variant="caption" tone="secondary">{t('sos.noCloud')}</Text></Card> : null}
        {row.locationOff && !row.cleared ? <Card><Text variant="caption" accessibilityRole="alert">{t('sos.locationOff')}</Text></Card> : null}
        {row.limited ? <Card><Text variant="caption" accessibilityRole="alert">{t('sos.limited')}</Text></Card> : null}
      </GuidedPage>
      {confirm ? (
        <ConfirmSheet title={t('clear.confirmTitle')} copy={t('clear.confirmCopy')} confirm={t('clear.send')} cancel={t('clear.keep')}
          onConfirm={allClear} onCancel={() => setConfirm(false)} />
      ) : null}
    </>
  );
}
