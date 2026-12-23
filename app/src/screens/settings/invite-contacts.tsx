/**
 * "Invite to Sahi" (FR-CON-2): pick a contact, read the exact text, then send it from this phone.
 * Nothing is sent without that tap; the code is held in memory only.
 */
import { useEffect, useState } from 'react';

import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { contactInfo, inviteCode, type Invitation } from '@/services/contact';
import { inviteText, sendInvite, useInvites } from '@/services/invite';
import { relay } from '@/services/relay/client';
import { useDbQuery } from '@/state/db';
import type { ContactInfo } from '@/state/db-api';
import { useSecure, type Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';

const STATUS: Record<ContactInfo['enrolment'], StringKey> = {
  unknown: 'contacts.notInvited', invited: 'contacts.invited', enrolled: 'contacts.joined',
  declined: 'contacts.declined', optedOut: 'contacts.optedOut',
};

function Confirm({ contact, onClose }: { contact: Contact; onClose: () => void }) {
  const t = useT();
  const demo = useSettings((s) => s.demo);
  const driverName = useSettings((s) => s.driverName);
  const sent = useInvites((s) => s.byPhone[contact.phone]);
  const [invitation, setInvitation] = useState<Invitation | null>(null);
  useEffect(() => {
    let current = true;
    void inviteCode(contact, false).then((v) => current && setInvitation(v));
    return () => { current = false; };
  }, [contact]);

  const again = async () => {
    setInvitation(null);
    const next = await inviteCode(contact, true);
    useInvites.setState((s) => {
      const byPhone = { ...s.byPhone };
      delete byPhone[contact.phone];
      return { byPhone };
    });
    setInvitation(next);
  };
  const note = sent ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(`invites.state.${sent}`)}</Text> : null;

  if (!invitation || 'problem' in invitation) {
    return (
      <TitleCard title={contact.name} copy={t(invitation ? `invites.problem.${invitation.problem}` : 'invites.getting')}>
        <Button title={t('invites.back')} variant="ghost" onPress={onClose} />
      </TitleCard>
    );
  }
  const done = sent === 'sent' || sent === 'delivered' || sent === 'unknown';
  return (
    <>
      <TitleCard title={t('invites.confirmTitle', { name: contact.name })} copy={t('invites.confirmCopy')}>
        <Text testID="invite-preview">{inviteText(driverName, invitation.code)}</Text>
        {note}
        {demo ? <Text variant="caption" tone="secondary">{t('invites.demo')}</Text> : null}
        {done
          ? <Button title={t('invites.again')} variant="secondary" onPress={() => void again()} />
          : <Button title={t('invites.send')} loading={sent === 'sending'} disabled={demo}
              onPress={() => void sendInvite(contact, invitation.code)} />}
        <Button title={t(done ? 'alerts.done' : 'invites.notNow')} variant="ghost" onPress={onClose} />
      </TitleCard>
      <Section title={t('invites.to')}>
        <Row icon="person" label={contact.name} detail={contact.phone} />
      </Section>
    </>
  );
}

export function InviteContacts({ first, onDone }: { first?: string; onDone: () => void }) {
  const t = useT();
  const contacts = useSecure((s) => s.contacts);
  const infos = useDbQuery(() => contacts.map((c) => contactInfo(c.id)));
  const sends = useInvites((s) => s.byPhone);
  const [chosen, setChosen] = useState(() => contacts.find((c) => c.id === first) ?? null);
  const configured = relay.configured();

  if (chosen) return <Confirm contact={chosen} onClose={() => setChosen(null)} />;
  return (
    <>
      <Scene><Envelope glyph="person" /></Scene>
      <TitleCard title={t('invites.title')} copy={t(configured ? 'invites.copy' : 'invites.unavailable')}>
        <Button title={t('alerts.done')} variant={configured ? 'ghost' : 'primary'} onPress={onDone} />
      </TitleCard>
      {configured && contacts.length ? (
        <Section title={t('contacts.yours')}>
          {contacts.map((c, i) => {
            const sent = sends[c.phone];
            const joined = infos[i]!.enrolment === 'enrolled';
            const open = infos[i]!.active && !joined;
            return (
              <Row key={c.id} icon="person" label={c.name} chevron={open} onPress={open ? () => setChosen(c) : undefined}
                detail={t(!infos[i]!.active ? 'contacts.inactive' : sent && !joined ? `invites.state.${sent}` : STATUS[infos[i]!.enrolment])} />
            );
          })}
        </Section>
      ) : null}
    </>
  );
}
