/** F5: the emergency inbox. */
import { router } from 'expo-router';
import type { ReactNode } from 'react';

import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope, type GlyphName } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT, type StringKey } from '@/i18n';
import { contactApi, refreshInbox, useContact } from '@/services/contact-role';
import { DAY_MS, type ContactRequest } from '@/services/relay/contact-role';
import { useSettings } from '@/state/settings';

import { kindLabel, Page, Unavailable, when, who } from './parts';
import { useInbox } from './use-inbox';

export default function Inbox() {
  const t = useT();
  const { demo, inbox, requests, now } = useInbox(refreshInbox);
  const push = useContact((s) => s.push);
  const both = useSettings((s) => s.role === 'both');
  const onBack = both && router.canGoBack() ? () => router.back() : undefined;

  if (!demo && !contactApi.configured()) return <Unavailable title={t('inbox.title')} onBack={onBack} />;

  const active = requests.filter((r) => r.status === 'active' && now - r.createdAt < DAY_MS);
  const earlier = requests.filter((r) => !active.includes(r));
  const open = (r: ContactRequest) => router.push({ pathname: '/contact/request/[id]', params: { id: r.id } });
  const row = (r: ContactRequest) => (
    <Row key={r.id} icon={r.status === 'active' ? 'sos' : 'check'} label={who(r)}
      detail={`${r.status === 'active' ? kindLabel(r) : t('request.okShort')} · ${when(r)}`} chevron onPress={() => open(r)} />
  );
  const state = (glyph: GlyphName, title: StringKey, copy: StringKey, action?: ReactNode) => (
    <>
      <Scene caption={demo ? t('live.demo') : undefined}><Envelope glyph={glyph} /></Scene>
      <TitleCard title={t(title)} copy={t(copy)}>{action}</TitleCard>
    </>
  );

  return (
    <Page title={t('inbox.title')} onBack={onBack}>
      {inbox === 'signedOut'
        ? state('lock', 'inbox.signedOut', 'inbox.signedOutCopy', <Button title={t('inbox.signIn')} onPress={() => router.push('/contact/verify')} />)
        : inbox === 'error'
          ? state('failed', 'inbox.error', 'inbox.errorCopy', <Button title={t('common.retry')} onPress={() => void refreshInbox()} />)
          : inbox === 'offline'
            ? (
              <>
                {state('minus', 'inbox.offline', 'inbox.offlineCopy')}
                {requests.length ? <Section title={t('inbox.saved')}>{requests.map(row)}</Section> : null}
              </>
            )
            : inbox !== 'ready' ? state('clock', 'inbox.checking', 'inbox.checkingCopy')
              : !requests.length ? state('bell', 'inbox.empty', 'inbox.emptyCopy')
                : (
                  <>
                    {active.length ? <Section title={t('inbox.now')}>{active.map(row)}</Section> : null}
                    {earlier.length ? <Section title={t('inbox.earlier')}>{earlier.map(row)}</Section> : null}
                  </>
                )}
      {push === false ? <TitleCard title={t('push.smsOnly')} copy={t('push.smsOnlyCopy')} /> : null}
      {inbox === 'signedOut' ? null : (
        <Section>
          <Row icon="settings" label={t('prefs.title')} chevron onPress={() => router.push('/contact/preferences')} />
        </Section>
      )}
    </Page>
  );
}
