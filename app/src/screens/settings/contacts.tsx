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
  activeContacts, contactInfo, hasUnsendableLetters, isLastActive, MAX_CONTACTS, removeContact, saveContact, syncContacts,
} from '@/services/contact';
import { relay } from '@/services/relay/client';
import { buildSosSms } from '@/services/sos-message';
import { useDbQuery } from '@/state/db';
import type { ContactInfo } from '@/state/db-api';
import { getSharedPhone, useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { spacing } from '@/theme';

import { InviteContacts } from './invite-contacts';
import { Page, useSubview } from './page';
import { ShareNumber } from './share-number';

type View_ = { at: 'add' } | { at: 'edit'; id: string } | { at: 'invite'; id?: string } | { at: 'name' } | { at: 'share' };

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

/** `onDone` gets the id of a contact with a new number, so they can be invited. */
function Editor({ id, onDone }: { id: string | null; onDone: (added?: string) => void }) {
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
    const contactId = old?.id ?? randomUUID();
    saveContact({ id: contactId, name: name.trim(), phone: number, relayStatus: old?.phone === number ? old.relayStatus : undefined }, active);
    push();
    onDone(active && old?.phone !== number ? contactId : undefined);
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
  const saved = (added?: string) => setView(added && relay.configured() ? { at: 'invite', id: added } : null);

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
        {view.at === 'invite' ? <InviteContacts first={view.id} onDone={done} /> : view.at === 'name' ? <DriverName onDone={done} />
          : view.at === 'share' ? <ShareNumber />
          : <Editor id={view.at === 'edit' ? view.id : null} onDone={saved} />}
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
        <Row icon="phone" label={t('myNumber.title')} detail={getSharedPhone()?.phone ?? t('myNumber.off')} chevron onPress={() => setView({ at: 'share' })} />
      </Section>
    </Page>
  );
}
