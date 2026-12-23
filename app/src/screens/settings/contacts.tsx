/** E6: emergency contacts, their role and state, and the name SOS texts use. */
import { randomUUID } from 'expo-crypto';
import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { View } from 'react-native';

import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Toggle } from '@/components/controls';
import { Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { egyptianMobile } from '@/screens/setup/phone-numbers';
import { sendTest, useSending } from '@/screens/setup/send-test';
import {
  activeContacts, contactInfo, hasUnsendableLetters, isLastActive, MAX_CONTACTS, removeContact, saveContact, syncContacts, type SyncResult,
} from '@/services/contact';
import { relay } from '@/services/relay/client';
import { buildSosSms } from '@/services/sos-message';
import { useDbQuery } from '@/state/db';
import type { ContactInfo } from '@/state/db-api';
import { useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { spacing } from '@/theme';

import { Page, useSubview } from './page';

type View_ = { at: 'add' } | { at: 'edit'; id: string } | { at: 'invite' } | { at: 'name' };

const INVITE: Partial<Record<ContactInfo['enrolment'], StringKey>> = {
  invited: 'contacts.invited', declined: 'contacts.declined', optedOut: 'contacts.optedOut', enrolled: 'contacts.joined',
};

/** "number · SMS and app alerts · Active" */
function useContactLine() {
  const t = useT();
  return (c: Contact, info: ContactInfo) => [
    c.phone,
    t(info.role === 'smsAndApp' ? 'contacts.smsAndApp' : 'contacts.smsOnly'),
    t(info.active ? 'contacts.active' : 'contacts.inactive'),
    ...(info.enrolment === 'invited' || info.enrolment === 'declined' || info.enrolment === 'optedOut' ? [t(INVITE[info.enrolment]!)] : []),
  ].join(' · ');
}

const push = () => void syncContacts().catch(() => {});

function Editor({ id, onDone }: { id: string | null; onDone: () => void }) {
  const t = useT();
  const contacts = useSecure((s) => s.contacts);
  const old = contacts.find((c) => c.id === id);
  const info = useDbQuery(() => (id ? contactInfo(id) : null));
  const demo = useSettings((s) => s.demo);
  const sending = useSending((s) => !!id && s.ids.includes(id));
  const [name, setName] = useState(old?.name ?? '');
  const [phone, setPhone] = useState(old?.phone ?? '');
  const [active, setActive] = useState(info?.active ?? true);
  const [error, setError] = useState<{ name?: StringKey; phone?: StringKey }>({});
  const [ask, setAsk] = useState<'remove' | 'off' | null>(null);
  const last = info?.lastTest?.result;
  const lastActive = !!id && isLastActive(id);

  const save = () => {
    const number = egyptianMobile(phone);
    const next = {
      name: name.trim() ? undefined : ('contacts.needName' as const),
      phone: !number ? ('contacts.badNumber' as const) : contacts.some((c) => c.id !== id && c.phone === number) ? ('contacts.duplicate' as const) : undefined,
    };
    setError(next);
    if (next.name || next.phone || !number) return;
    saveContact({ id: old?.id ?? randomUUID(), name: name.trim(), phone: number, relayStatus: old?.phone === number ? old.relayStatus : undefined }, active);
    push();
    onDone();
  };

  return (
    <>
      <TitleCard title={old ? t('contacts.editTitle', { name: old.name }) : t('contacts.someone')} copy={old ? undefined : t('contacts.someoneCopy')}>
        <Field label={t('contacts.name')} value={name} onChangeText={setName} autoComplete="name" error={error.name ? t(error.name) : null} />
        <Field label={t('contacts.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" error={error.phone ? t(error.phone) : null} />
        <Text variant="caption" tone="secondary">{t('contacts.egyptian')}</Text>
        {old ? (
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md }}>
            <Text style={{ flex: 1 }}>{t('contacts.activeToggle')}</Text>
            <Toggle label={t('contacts.activeToggle')} value={active}
              onChange={(on) => (!on && lastActive ? setAsk('off') : setActive(on))} />
          </View>
        ) : null}
        {active ? null : <Text variant="caption" tone="secondary" accessibilityLiveRegion="polite">{t('contacts.inactiveCopy')}</Text>}
        <Button title={t('contacts.save')} onPress={save} />
        {old ? (
          <>
            <Button title={t('contacts.testSend')} variant="secondary" loading={sending} disabled={demo || old.phone !== phone} onPress={() => void sendTest(old)} />
            <Text variant="caption" tone="secondary" accessibilityLiveRegion="polite">
              {t(demo ? 'contacts.testDemo' : sending ? 'contacts.testSending' : !last ? 'contacts.testNone'
                : last === 'delivered' ? 'contacts.testDelivered' : last === 'failed' ? 'contacts.testFailed' : 'contacts.testUnconfirmed')}
            </Text>
            <Button title={t('contacts.removeContact')} icon="delete" variant="ghost" onPress={() => setAsk('remove')} />
          </>
        ) : null}
      </TitleCard>
      {ask === 'off' ? (
        <ConfirmSheet title={t('contacts.lastOffTitle')} copy={t('contacts.lastOffCopy')} confirm={t('contacts.lastOff')} cancel={t('contacts.keepOn')}
          destructive onConfirm={() => { setActive(false); setAsk(null); }} onCancel={() => setAsk(null)} />
      ) : null}
      {ask === 'remove' && old ? (
        <ConfirmSheet title={t('contacts.removeTitle', { name: old.name })}
          copy={lastActive ? t('contacts.removeLast', { name: old.name }) : t('contacts.removeCopy', { name: old.name })}
          confirm={t('contacts.removeContact')} cancel={t('contacts.keep')} destructive
          onConfirm={() => { removeContact(old.id); push(); onDone(); }} onCancel={() => setAsk(null)} />
      ) : null}
    </>
  );
}

function Invite({ onDone }: { onDone: () => void }) {
  const t = useT();
  const contacts = useSecure((s) => s.contacts);
  const infos = useDbQuery(() => contacts.map((c) => contactInfo(c.id)));
  const [result, setResult] = useState<SyncResult | 'busy' | null>(null);
  const configured = relay.configured();
  const send = async () => {
    setResult('busy');
    setResult(await syncContacts().catch(() => 'failed' as const));
  };
  return (
    <>
      <Scene><Envelope glyph="person" /></Scene>
      <TitleCard title={t('contacts.inviteTitle')} copy={t(configured ? 'contacts.inviteCopy' : 'contacts.inviteUnavailable')}>
        {result === 'ok' ? <Text accessibilityRole="alert">{t('contacts.inviteDone')}</Text> : null}
        {result === 'failed' ? <Text accessibilityRole="alert">{t('contacts.inviteFailed')}</Text> : null}
        {configured ? <Button title={t('contacts.inviteSend')} loading={result === 'busy'} disabled={!contacts.length} onPress={() => void send()} /> : null}
        <Button title={t('alerts.done')} variant={configured ? 'ghost' : 'primary'} onPress={onDone} />
      </TitleCard>
      {configured && contacts.length ? (
        <Section title={t('contacts.yours')}>
          {contacts.map((c, i) => (
            <Row key={c.id} icon="person" label={c.name}
              detail={t(!infos[i]!.active ? 'contacts.inactive' : (INVITE[infos[i]!.enrolment] ?? 'contacts.notInvited'))} />
          ))}
        </Section>
      ) : null}
    </>
  );
}

/** The name the SOS text carries, with the exact text the phone would send. */
function DriverName({ onDone }: { onDone: () => void }) {
  const t = useT();
  const saved = useSettings((s) => (s.driverName === 'Driver' ? '' : (s.driverName ?? '')));
  const [name, setName] = useState(saved);
  const [now] = useState(() => Date.now());
  return (
    <TitleCard title={t('name.title')} copy={t('name.copy')}>
      <Field label={t('name.label')} value={name} onChangeText={setName} maxLength={60} autoComplete="name" />
      {hasUnsendableLetters(name) ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t('name.latin')}</Text> : null}
      <Text variant="caption" tone="secondary">{t('name.preview')}</Text>
      <Text testID="sms-preview" selectable>{buildSosSms({ kind: 'manual', name, trigger: now, now, fix: null })}</Text>
      <Text variant="caption" tone="secondary">{t('name.location')}</Text>
      <Button title={t('contacts.save')} onPress={() => { useSettings.getState().set({ driverName: name.trim() || 'Driver' }); push(); onDone(); }} />
    </TitleCard>
  );
}

export default function Contacts() {
  const t = useT();
  const unavailable = useSecure((s) => s.contactsUnavailable);
  const contacts = useSecure((s) => s.contacts);
  const infos = useDbQuery(() => contacts.map((c) => contactInfo(c.id)));
  const anyActive = useDbQuery(() => activeContacts(contacts).length > 0);
  const name = useSettings((s) => (s.driverName === 'Driver' ? '' : (s.driverName ?? '')));
  const [view, setView] = useSubview<View_>();
  const line = useContactLine();
  // Picks up "accepted" and "has the app" from the service.
  useFocusEffect(useCallback(() => { if (useSecure.getState().reloadContacts()?.length) push(); }, []));
  const done = () => setView(null);

  if (unavailable) {
    return (
      <Page title={t('contacts.title')}>
        <TitleCard title={t('health.contactsUnavailable')} copy={t('health.contactsUnavailableSub')}>
          <Button title={t('common.retry')} onPress={() => { useSecure.getState().reloadContacts(); }} />
        </TitleCard>
      </Page>
    );
  }

  if (view) {
    return (
      <Page title={t('contacts.title')} onBack={done}>
        {view.at === 'invite' ? <Invite onDone={done} /> : view.at === 'name' ? <DriverName onDone={done} />
          : <Editor id={view.at === 'edit' ? view.id : null} onDone={done} />}
      </Page>
    );
  }
  return (
    <Page
      title={t('contacts.title')}
      actions={
        <>
          {contacts.length < MAX_CONTACTS ? <Button title={t('contacts.add')} onPress={() => setView({ at: 'add' })} /> : null}
          <Button title={t('contacts.invite')} variant="secondary" onPress={() => setView({ at: 'invite' })} />
        </>
      }
    >
      <Scene><Envelope glyph="person" /></Scene>
      {anyActive ? null : (
        <TitleCard title={t('contacts.nobodyTitle')} copy={t(contacts.length ? 'contacts.nobodyOff' : 'contacts.nobodyNone')} />
      )}
      {contacts.length ? (
        <Section title={t('contacts.yours')} footer={contacts.length >= MAX_CONTACTS ? t('contacts.max') : undefined}>
          {contacts.map((c, i) => (
            <Row key={c.id} icon="person" label={c.name} detail={line(c, infos[i]!)} chevron onPress={() => setView({ at: 'edit', id: c.id })} />
          ))}
        </Section>
      ) : null}
      <Section>
        <Row icon="sms" label={t('name.title')} detail={name || t('name.none')} chevron onPress={() => setView({ at: 'name' })} />
      </Section>
    </Page>
  );
}
