import { Field } from '@/components/field';
import { useState } from 'react';
import { View } from 'react-native';

import { Button } from '@/components/button';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { isValidPhone, normalizeE164 } from '@/services/phone';
import { syncRelayContacts } from '@/services/relay/contacts';
import { useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { spacing } from '@/theme';

const MAX = 5;

export function ContactsEditor() {
  const t = useT();
  const contacts = useSecure((s) => s.contacts);
  const setContacts = useSecure((s) => s.setContacts);
  const driverName = useSettings((s) => s.driverName ?? 'Driver');
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [error, setError] = useState<string | null>(null);

  const sync = (updated: Contact[]) => {
    setContacts(updated);
    void syncRelayContacts(driverName, updated).then((synced) => {
      setContacts(synced);
    });
  };

  const add = () => {
    const normalized = normalizeE164(phone);
    if (!name.trim() || !isValidPhone(normalized)) {
      setError(t('contacts.invalid'));
      return;
    }
    const newContact: Contact = {
      id: `${Date.now()}`,
      name: name.trim(),
      phone: normalized,
      relayStatus: 'pending',
    };
    const updated = [...contacts, newContact];
    setName('');
    setPhone('');
    setError(null);
    sync(updated);
  };

  const remove = (id: string) => {
    const updated = contacts.filter((c) => c.id !== id);
    sync(updated);
  };

  return (
    <View style={{ gap: spacing.xs }}>
      <Section footer={t('contacts.max')}>
        {contacts.length === 0 ? <Row label={t('contacts.empty')} /> : null}
        {contacts.map((c) => (
          <Row
            key={c.id}
            icon="person"
            label={c.name}
            detail={`${c.phone} · ${t(`contacts.status.${c.relayStatus ?? 'pending'}`)}`}
            right={<Button title={t('contacts.remove')} variant="ghost" onPress={() => remove(c.id)} />}
          />
        ))}
      </Section>
      {contacts.length < MAX ? (
        <Card style={{ gap: spacing.sm }}>
          <Text variant="headline" accessibilityRole="header" style={{ paddingBottom: spacing.xs }}>
            {t('contacts.add')}
          </Text>
          <Field value={name} onChangeText={setName} autoComplete="name" label={t('contacts.name')} />
          <Field value={phone} onChangeText={setPhone} label={t('contacts.phone')} keyboardType="phone-pad" autoComplete="tel" />
          {error ? (
            <Text variant="caption" tone="secondary" accessibilityLiveRegion="polite" selectable>
              {error}
            </Text>
          ) : null}
          <Button title={t('contacts.add')} icon="add" onPress={add} />
          <Text variant="caption" tone="secondary" style={{ paddingTop: spacing.xs }}>
            {t('contacts.consentNote')}
          </Text>
        </Card>
      ) : null}
    </View>
  );
}
