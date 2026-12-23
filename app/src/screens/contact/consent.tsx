/** F3: what a contact can see, agreed before anything is shown. No driver permissions are asked. */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { TitleCard } from '@/components/flow';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { acceptInvite, contactApi, declineInvite, enterContactRole, startOver, useContact, type InviteProblem } from '@/services/contact-role';
import { spacing } from '@/theme';

import { backTo, Page, Unavailable, useGo } from './parts';

export default function Consent() {
  const t = useT();
  const go = useGo();
  const invite = useContact((s) => s.invite);
  const [error, setError] = useState<'offline' | 'otherNumber' | null>(null);
  const [busy, setBusy] = useState(false);
  const [declined, setDeclined] = useState(false);
  const back = backTo('/role');

  if (!contactApi.configured()) return <Unavailable title={t('contactMode.title')} onBack={back} />;
  if (declined) {
    return (
      <Page title={t('contactMode.title')} step={2}>
        <TitleCard title={t('invite.declined')} copy={t('invite.declinedCopy')}>
          <Button title={t('alerts.done')} onPress={() => router.replace('/')} />
        </TitleCard>
      </Page>
    );
  }

  // A code the service refuses is corrected where it was typed.
  const failed = (problem: InviteProblem) => {
    if (problem === 'offline' || problem === 'otherNumber') return setError(problem);
    useContact.setState({ problem });
    router.replace('/contact/invite');
  };
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    await action();
    setBusy(false);
  };
  const agree = () => run(async () => {
    const result = await acceptInvite();
    if (result !== 'accepted') return failed(result);
    enterContactRole();
    go('/contact/inbox');
  });
  const decline = () => run(async () => {
    const result = await declineInvite();
    if (result !== 'declined') return failed(result);
    setDeclined(true);
  });
  const replaceNumber = () => run(async () => {
    if (!(await startOver())) return setError('offline');
    await agree();
  });

  return (
    <Page title={t('contactMode.title')} step={2} onBack={back}>
      <TitleCard title={t('consent.title')} copy={t('consent.copy')} />
      <Section title={t('consent.see')}>
        <Row icon="sos" label={t('consent.details')} detail={t('consent.detailsCopy')} />
        <Row icon="location" label={t('consent.location')} detail={t('consent.locationCopy')} />
        <Row icon="notifications" label={t('consent.choice')} detail={t('consent.choiceCopy')} />
      </Section>
      <Card style={{ gap: spacing.sm }}>
        {error ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(`invite.error.${error}`)}</Text> : null}
        {!invite
          ? <Button title={t('consent.codeFirst')} onPress={() => router.replace('/contact/invite')} />
          : error === 'otherNumber'
            ? <Button title={t('consent.useThisNumber')} loading={busy} onPress={() => void replaceNumber()} />
            : <Button title={t('consent.agree')} loading={busy} onPress={() => void agree()} />}
        {invite ? <Button title={t('consent.decline')} variant="ghost" disabled={busy} onPress={() => void decline()} /> : null}
      </Card>
    </Page>
  );
}
