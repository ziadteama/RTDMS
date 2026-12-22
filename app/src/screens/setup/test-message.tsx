import { router, useLocalSearchParams } from 'expo-router';

import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope, type GlyphName } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT, type StringKey } from '@/i18n';
import { db } from '@/state/db';
import { useDbQuery } from '@/state/db-api';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { sendTest, useSending } from './send-test';
import { SetupPage } from './setup-page';

type View = 'demo' | 'not-sent' | 'sending' | 'delivered' | 'unconfirmed' | 'failed';
const COPY: Record<View, [GlyphName, StringKey, StringKey]> = {
  demo: ['sms', 'test.title', 'test.demo'],
  'not-sent': ['sms', 'test.title', 'test.copy'],
  sending: ['clock', 'test.sending', 'test.sendingCopy'],
  delivered: ['delivered', 'test.delivered', 'test.deliveredCopy'],
  unconfirmed: ['unknown', 'test.unconfirmed', 'test.unconfirmedCopy'],
  failed: ['failed', 'test.failed', 'test.failedCopy'],
};

export default function TestMessage() {
  const t = useT();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const contact = useSecure((s) => s.contacts.find((c) => c.id === id) ?? s.contacts[0]);
  const demo = useSettings((s) => s.demo);
  const sending = useSending((s) => !!contact && s.ids.includes(contact.id));
  const last = useDbQuery(() => (contact ? db.contact(contact.id)?.lastTest ?? null : null));
  const next = () => router.push('/ready');

  if (!contact) {
    return (
      <SetupPage step="test">
        <TitleCard title={t('contacts.none')} copy={t('contacts.noneCopy')}>
          <Button title={t('onb.continue')} onPress={next} />
        </TitleCard>
      </SetupPage>
    );
  }
  // 'sent' without a delivery report is not proof that it arrived.
  const view: View = demo ? 'demo' : sending ? 'sending' : !last ? 'not-sent'
    : last.result === 'delivered' ? 'delivered' : last.result === 'failed' ? 'failed' : 'unconfirmed';
  const [glyph, title, copy] = COPY[view];
  const again = view === 'unconfirmed' || view === 'failed';
  const send = <Button title={t(again ? 'common.retry' : 'test.send')} onPress={() => void sendTest(contact)} />;

  return (
    <SetupPage
      step="test"
      actions={
        view === 'not-sent' ? <>{send}<Button title={t('test.skip')} variant="ghost" onPress={next} /></>
          : again ? <>{send}<Button title={t('onb.continue')} variant="secondary" onPress={next} /></>
          : <Button title={t('onb.continue')} onPress={next} />
      }
    >
      <Scene><Envelope glyph={glyph} /></Scene>
      <TitleCard title={t(title)} copy={t(copy, { name: contact.name })} />
      <Section title={t('test.recipient')}>
        <Row icon="person" label={contact.name} detail={contact.phone} />
      </Section>
    </SetupPage>
  );
}
