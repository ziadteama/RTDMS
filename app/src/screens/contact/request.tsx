/** F6: one emergency. Calls and maps open only on a tap; "I'm on it" shows once the server has it. */
import { useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { Linking } from 'react-native';

import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { useT, type StringKey } from '@/i18n';
import { acknowledge, contactApi, refreshRequest } from '@/services/contact-role';
import type { ContactRequest } from '@/services/relay/contact-role';
import { spacing } from '@/theme';
import { formatTime } from '@/utils/format';

import { backTo, kindLabel, Page, Unavailable, when, who } from './parts';
import { useInbox } from './use-inbox';

/** Call and Maps. Without a number from the service, the dialler opens for the contact to pick one. */
function Actions({ request, maps, onFailed }: { request: ContactRequest; maps: boolean; onFailed: (key: StringKey) => void }) {
  const t = useT();
  const { driverPhone } = request;
  const location = maps ? request.location : null;
  const openUrl = (url: string, failed: StringKey) => void Linking.openURL(url).catch(() => onFailed(failed));
  return (
    <>
      <Button title={t(driverPhone ? 'request.call' : 'request.dialler')} icon="call" variant="secondary"
        onPress={() => openUrl(`tel:${driverPhone ?? ''}`, 'request.callFailed')} />
      {driverPhone ? null : <Text variant="caption" tone="secondary">{t('request.noNumber')}</Text>}
      {location ? (
        <Button title={t('request.maps')} icon="location" variant="secondary"
          onPress={() => openUrl(`geo:${location.lat},${location.lon}?q=${location.lat},${location.lon}`, 'request.mapsFailed')} />
      ) : null}
    </>
  );
}

export default function Request() {
  const t = useT();
  const { id } = useLocalSearchParams<{ id: string }>();
  const refresh = useCallback(() => refreshRequest(id), [id]);
  const { demo, inbox, requests, now } = useInbox(refresh);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<StringKey | null>(null);
  const back = backTo('/contact/inbox');
  const request = requests.find((r) => r.id === id);
  const page = (children: React.ReactNode) => <Page title={t('request.title')} onBack={back}>{children}</Page>;

  if (!demo && !contactApi.configured()) return <Unavailable title={t('request.title')} onBack={back} />;
  if (!request) {
    return page(
      <TitleCard title={t(inbox === 'loading' || inbox === 'idle' ? 'inbox.checking' : inbox === 'signedOut' ? 'inbox.signedOut' : 'request.gone')}
        copy={t(inbox === 'error' || inbox === 'offline' ? 'inbox.errorCopy' : 'request.goneCopy')}>
        <Button title={t('common.back')} onPress={back} />
      </TitleCard>,
    );
  }

  const offline = inbox === 'offline';
  const ok = request.status !== 'active';
  const expired = request.locationExpiresAt <= now;
  const onIt = async () => {
    setBusy(true);
    setNote(null);
    if (!(await acknowledge(request.id).catch(() => false))) setNote('request.notSent');
    setBusy(false);
  };
  const summary = (
    <Card style={{ gap: spacing.xs }}>
      <Text variant="caption" tone="secondary">{kindLabel(request)}{demo ? ` · ${t('live.demo')}` : ''}</Text>
      <Text variant="title" accessibilityRole="header">{who(request)}</Text>
      <Text tone="secondary">{when(request)}</Text>
    </Card>
  );
  const actions = (
    <Card style={{ gap: spacing.sm }}>
      {!ok && !request.onIt && !offline && !demo ? <Button title={t('request.onIt')} loading={busy} onPress={() => void onIt()} /> : null}
      {note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(note)}</Text> : null}
      <Actions request={request} maps={!ok && !offline} onFailed={setNote} />
    </Card>
  );

  if (ok) {
    return page(
      <>
        <Scene><Envelope glyph="check" /></Scene>
        <TitleCard title={t('request.ok')} copy={t('request.okCopy', { name: who(request) })} />
        <Section title={t('inbox.earlier')}><Row icon="check" label={kindLabel(request)} detail={when(request)} /></Section>
        {actions}
      </>,
    );
  }
  return page(
    <>
      {offline ? <TitleCard title={t('inbox.offline')} copy={t('request.offlineCopy')} /> : null}
      {summary}
      {request.onIt && !offline ? (
        <Section><Row icon="check" label={t('request.youAreOnIt')} detail={t('request.youAreOnItCopy', { name: who(request) })} /></Section>
      ) : null}
      {offline ? null : request.location ? (
        <Section title={t('request.lastLocation')} footer={t('request.locationLimit')}>
          <Row icon="location" label={`${request.location.lat.toFixed(5)}, ${request.location.lon.toFixed(5)}`}
            detail={request.location.at ? formatTime(request.location.at) : undefined} />
        </Section>
      ) : (
        <TitleCard title={t(expired ? 'request.expired' : 'request.noLocation')} copy={t(expired ? 'request.expiredCopy' : 'request.noLocationCopy')} />
      )}
      {actions}
    </>,
  );
}
