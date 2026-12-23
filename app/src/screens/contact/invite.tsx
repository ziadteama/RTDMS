/** F1: the invitation code, or declining it. Nothing reaches the service until consent or decline. */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { Field } from '@/components/field';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { useT, type StringKey } from '@/i18n';
import { contactApi, declineInvite, normalizeCode, useContact } from '@/services/contact-role';

import { backTo, Page, Unavailable } from './parts';

export default function Invite() {
  const t = useT();
  const [code, setCode] = useState(() => useContact.getState().invite);
  const problem = useContact((s) => s.problem);
  const [bad, setBad] = useState<StringKey | null>(null);
  const [declined, setDeclined] = useState(false);
  const [busy, setBusy] = useState(false);
  const error = bad ?? (problem ? (`invite.error.${problem}` as const) : null);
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
  /** Keeps the code for the next step, or says what is wrong with it. */
  const keep = () => {
    const invite = normalizeCode(code);
    if (!invite) {
      setBad(code.trim() ? 'invite.badFormat' : 'invite.missing');
      return false;
    }
    setBad(null);
    useContact.setState({ invite, problem: null });
    return true;
  };
  const next = () => {
    if (keep()) router.push('/contact/consent');
  };
  const decline = async () => {
    if (!keep()) return;
    setBusy(true);
    const result = await declineInvite();
    setBusy(false);
    if (result === 'declined') setDeclined(true);
    else useContact.setState({ problem: result });
  };
  return (
    <Page title={t('contactMode.title')} step={1} onBack={back}>
      <Scene><Envelope glyph="person" /></Scene>
      <TitleCard title={t('invite.title')} copy={t('invite.copy')}>
        <Field label={t('invite.label')} placeholder={t('invite.hint')} value={code} autoCapitalize="characters" autoCorrect={false}
          onChangeText={(v) => { setCode(v); setBad(null); useContact.setState({ problem: null }); }} error={error ? t(error) : null} />
        <Button title={t('onb.continue')} onPress={next} />
        <Button title={t('invite.decline')} variant="ghost" loading={busy} onPress={() => void decline()} />
      </TitleCard>
    </Page>
  );
}
