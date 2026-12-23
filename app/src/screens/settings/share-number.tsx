/** FR-CON-4: the driver's own number, shared with app contacts only if they choose to. */
import { useState } from 'react';

import { Button } from '@/components/button';
import { Field } from '@/components/field';
import { TitleCard } from '@/components/flow';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { egyptianMobile } from '@/screens/setup/phone-numbers';
import { shareDriverPhone } from '@/services/contact';
import { relay } from '@/services/relay/client';
import { getSharedPhone, useSecure } from '@/state/secure';

export function ShareNumber() {
  const t = useT();
  const [shared, setShared] = useState(() => getSharedPhone()?.phone ?? null);
  const [number, setNumber] = useState(shared ?? '');
  const [bad, setBad] = useState(false);
  const [note, setNote] = useState<StringKey | null>(null);
  const [busy, setBusy] = useState(false);

  if (!relay.configured()) return <TitleCard title={t('myNumber.title')} copy={t('myNumber.unavailable')} />;

  const save = async (phone: string | null) => {
    setShared(phone);
    setNumber(phone ?? '');
    setNote(null);
    setBusy(true);
    const result = await shareDriverPhone(phone);
    setBusy(false);
    // With no contact and no registration there is nothing to send it with yet.
    setNote(result !== 'ok' ? 'myNumber.failed' : useSecure.getState().contacts.length || relay.registered() ? 'myNumber.ok' : 'myNumber.later');
  };
  const share = () => {
    const phone = egyptianMobile(number);
    setBad(!phone);
    if (phone) void save(phone);
  };

  return (
    <TitleCard title={t('myNumber.title')} copy={t('myNumber.copy')}>
      <Field label={t('myNumber.label')} value={number} onChangeText={(v) => { setNumber(v); setBad(false); }}
        keyboardType="phone-pad" autoComplete="tel" error={bad ? t('contacts.badNumber') : null} />
      {note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(note)}</Text> : null}
      <Button title={t('myNumber.save')} loading={busy} onPress={share} />
      {shared ? <Button title={t('myNumber.stop')} variant="ghost" disabled={busy} onPress={() => void save(null)} /> : null}
    </TitleCard>
  );
}
