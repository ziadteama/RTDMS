/** E8: the paired unit and the contacts who get app alerts (FR-ACC-3). */
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';

import { ConfirmSheet } from '@/components/choice-sheet';
import { Scene, TitleCard } from '@/components/flow';
import { DashboardUnit } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT, type StringKey } from '@/i18n';
import { contactInfo, revokeApp, syncContacts } from '@/services/contact';
import { relay } from '@/services/relay/client';
import { useDbQuery } from '@/state/db';
import { useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { Page } from './page';

export default function Devices() {
  const t = useT();
  const paired = useSettings((s) => !!s.bleName);
  const contacts = useSecure((s) => s.contacts);
  const withApp = useDbQuery(() => contacts.filter((c) => contactInfo(c.id).role === 'smsAndApp'));
  const [ask, setAsk] = useState<Contact | null>(null);
  const [note, setNote] = useState<StringKey | null>(null);
  useFocusEffect(useCallback(() => { if (useSecure.getState().contacts.length) void syncContacts().catch(() => {}); }, []));

  const revoke = async (contact: Contact) => {
    setAsk(null);
    setNote('devices.removing');
    const result = await revokeApp(contact.id).catch(() => 'failed' as const);
    setNote(result === 'ok' ? 'devices.removed' : result === 'failed' ? 'devices.failed' : 'devices.unavailable');
  };

  return (
    <Page title={t('settings.devices')}>
      <Scene><DashboardUnit mode="phone" /></Scene>
      <Section title={t('devices.unit')}>
        {paired
          ? <Row icon="camera" label={t('settings.unit')} detail={t('devices.owned')} chevron onPress={() => router.push('/settings/unit')} />
          : <Row icon="camera" label={t('devices.noUnit')} chevron onPress={() => router.push('/pair')} />}
      </Section>
      <Section title={t('devices.contacts')}>
        {!relay.configured() ? <Row label={t('devices.unavailable')} />
          : !withApp.length ? <Row label={t('devices.none')} />
          : withApp.map((c) => <Row key={c.id} icon="person" label={c.name} detail={t('devices.active')} chevron onPress={() => setAsk(c)} />)}
      </Section>
      {note ? <TitleCard title={t(note)} /> : null}
      {ask ? (
        <ConfirmSheet title={t('devices.revokeTitle', { name: ask.name })} copy={t('devices.revokeCopy', { name: ask.name })}
          confirm={t('devices.revoke')} cancel={t('devices.keep')} destructive onConfirm={() => void revoke(ask)} onCancel={() => setAsk(null)} />
      ) : null}
    </Page>
  );
}
