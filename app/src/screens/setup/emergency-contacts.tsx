import { randomUUID } from 'expo-crypto';
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope, PhoneSettings } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { db } from '@/state/db';
import { useSecure } from '@/state/secure';

import { egyptianMobile } from './phone-numbers';
import { useSetupStep } from './progress';
import { SetupPage } from './setup-page';

const MAX = 5;

export default function EmergencyContacts() {
  const t = useT();
  const unavailable = useSecure((s) => s.contactsUnavailable);
  const contacts = useSecure((s) => s.contacts);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [error, setError] = useState<{ name?: StringKey; phone?: StringKey }>({});
  useSetupStep('/emergency-contacts');

  const save = () => {
    const number = egyptianMobile(phone);
    const next = {
      name: name.trim() ? undefined : ('contacts.needName' as const),
      phone: !number ? ('contacts.badNumber' as const) : contacts.some((c) => c.phone === number) ? ('contacts.duplicate' as const) : undefined,
    };
    setError(next);
    if (next.name || next.phone || !number || contacts.length >= MAX) return;
    const id = randomUUID();
    useSecure.getState().setContacts([...contacts, { id, name: name.trim(), phone: number, active: true }]);
    db.saveContact({ id, role: 'sms', active: true, enrolment: 'unknown', lastTest: null });
    setName('');
    setPhone('');
    setAdding(false);
  };
  const test = (id?: string) => router.push({ pathname: '/test-message', params: id ? { id } : {} });

  if (unavailable) {
    return (
      <SetupPage step="contacts">
        <TitleCard title={t('health.contactsUnavailable')} copy={t('health.contactsUnavailableSub')}>
          <Button title={t('common.retry')} onPress={() => { useSecure.getState().reloadContacts(); }} />
        </TitleCard>
      </SetupPage>
    );
  }

  if (adding) {
    return (
      <SetupPage step="contacts" onBack={() => { setAdding(false); setError({}); }}>
        <Scene><Envelope glyph="person" /></Scene>
        <TitleCard title={t('contacts.someone')} copy={t('contacts.someoneCopy')}>
          <Field label={t('contacts.name')} value={name} onChangeText={setName} autoComplete="name" error={error.name ? t(error.name) : null} />
          <Field label={t('contacts.phone')} value={phone} onChangeText={setPhone} keyboardType="phone-pad" autoComplete="tel" error={error.phone ? t(error.phone) : null} />
          <Text variant="caption" tone="secondary">{t('contacts.egyptian')}</Text>
          <Button title={t('contacts.save')} onPress={save} />
        </TitleCard>
      </SetupPage>
    );
  }
  if (!contacts.length) {
    return (
      <SetupPage step="contacts">
        <Scene><PhoneSettings glyph="person" switches={false} /></Scene>
        <TitleCard title={t('contacts.none')} copy={t('contacts.noneCopy')}>
          <Button title={t('contacts.addOne')} onPress={() => setAdding(true)} />
          <Button title={t('cal.skip')} variant="ghost" onPress={() => router.push('/ready')} />
        </TitleCard>
      </SetupPage>
    );
  }
  return (
    <SetupPage
      step="contacts"
      actions={
        <>
          <Button title={t('contacts.test')} onPress={() => test()} />
          {contacts.length < MAX ? <Button title={t('contacts.another')} variant="secondary" onPress={() => setAdding(true)} /> : null}
        </>
      }
    >
      <Scene><PhoneSettings glyph="check" switches={false} /></Scene>
      <Section title={t('contacts.yours')} footer={contacts.length >= MAX ? t('contacts.max') : undefined}>
        {contacts.map((c) => <Row key={c.id} icon="person" label={c.name} detail={c.phone} chevron onPress={() => test(c.id)} />)}
      </Section>
    </SetupPage>
  );
}
