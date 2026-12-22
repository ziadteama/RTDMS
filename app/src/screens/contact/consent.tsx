/** F3: what a contact can see, agreed before anything is shown. No driver permissions are asked. */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { TitleCard } from '@/components/flow';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { acceptInvite, contactApi, enterContactRole, signedIn, useContact } from '@/services/contact-role';
import { spacing } from '@/theme';

import { backTo, Page, Unavailable, useGo } from './parts';

export default function Consent() {
  const t = useT();
  const go = useGo();
  const identity = useContact((s) => s.identity);
  const invite = useContact((s) => s.invite);
  const [error, setError] = useState<StringKey | null>(null);
  const [busy, setBusy] = useState(false);
  const [declined, setDeclined] = useState(false);
  const back = backTo('/role');

  if (!contactApi.configured()) return <Unavailable title={t('contactMode.title')} onBack={back} />;
  if (declined) {
    return (
      <Page title={t('contactMode.title')} step={3} onBack={() => setDeclined(false)}>
        <TitleCard title={t('invite.declined')} copy={t('invite.declinedCopy')}>
          <Button title={t('alerts.done')} onPress={() => router.replace('/')} />
        </TitleCard>
      </Page>
    );
  }

  const agree = async () => {
    setBusy(true);
    setError(null);
    const result = await acceptInvite();
    setBusy(false);
    if (result === 'accepted') {
      enterContactRole();
      return go('/contact/inbox');
    }
    setError(result === 'mismatch' ? 'consent.mismatch' : result === 'expired' ? 'consent.expired'
      : result === 'signedOut' ? 'consent.signedOut' : 'verify.offline');
  };

  const missing = !signedIn(identity) ? '/contact/verify' as const : !invite ? '/contact/invite' as const : null;
  return (
    <Page title={t('contactMode.title')} step={3} onBack={back}>
      <TitleCard title={t('consent.title')} copy={t('consent.copy')} />
      <Section title={t('consent.see')}>
        <Row icon="sos" label={t('consent.details')} detail={t('consent.detailsCopy')} />
        <Row icon="location" label={t('consent.location')} detail={t('consent.locationCopy')} />
        <Row icon="notifications" label={t('consent.choice')} detail={t('consent.choiceCopy')} />
      </Section>
      <Card style={{ gap: spacing.sm }}>
        {error ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(error)}</Text> : null}
        {missing
          ? <Button title={t(missing === '/contact/verify' ? 'consent.verifyFirst' : 'consent.codeFirst')} onPress={() => router.replace(missing)} />
          : <Button title={t('consent.agree')} loading={busy} onPress={() => void agree()} />}
        {error === 'consent.mismatch' || error === 'consent.expired'
          ? <Button title={t('consent.otherCode')} variant="secondary" onPress={() => router.replace('/contact/invite')} /> : null}
        <Button title={t('consent.decline')} variant="ghost" onPress={() => { useContact.setState({ invite: '' }); setDeclined(true); }} />
      </Card>
    </Page>
  );
}
