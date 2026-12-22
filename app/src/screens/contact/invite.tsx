/** F1: the invitation code, or declining it. */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { useT } from '@/i18n';
import { contactApi, useContact } from '@/services/contact-role';

import { backTo, Page, Unavailable } from './parts';

export default function Invite() {
  const t = useT();
  const [code, setCode] = useState(() => useContact.getState().invite);
  const [error, setError] = useState(false);
  const [declined, setDeclined] = useState(false);
  const back = backTo('/role');

  if (!contactApi.configured()) return <Unavailable title={t('contactMode.title')} onBack={back} />;
  if (declined) {
    return (
      <Page title={t('contactMode.title')} step={1} onBack={() => setDeclined(false)}>
        <Scene><Envelope glyph="minus" /></Scene>
        <TitleCard title={t('invite.declined')} copy={t('invite.declinedCopy')}>
          <Button title={t('alerts.done')} onPress={back} />
        </TitleCard>
      </Page>
    );
  }
  const next = () => {
    const invite = code.replace(/\s/g, '');
    if (!invite) return setError(true);
    useContact.setState({ invite });
    router.push('/contact/verify');
  };
  return (
    <Page title={t('contactMode.title')} step={1} onBack={back}>
      <Scene><Envelope glyph="person" /></Scene>
      <TitleCard title={t('invite.title')} copy={t('invite.copy')}>
        <Field label={t('invite.label')} placeholder={t('invite.hint')} value={code} autoCapitalize="none" autoCorrect={false}
          onChangeText={(v) => { setCode(v); setError(false); }} error={error ? t('invite.missing') : null} />
        <Button title={t('onb.continue')} onPress={next} />
        <Button title={t('invite.decline')} variant="ghost" onPress={() => { useContact.setState({ invite: '' }); setDeclined(true); }} />
      </TitleCard>
    </Page>
  );
}
