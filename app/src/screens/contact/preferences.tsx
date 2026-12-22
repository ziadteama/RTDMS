/** F7: the contact's own settings: opt out, or also use Sahi as a driver. */
import { router } from 'expo-router';
import { useState } from 'react';

import { Button } from '@/components/button';
import { Car } from '@/components/car';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Scene, TitleCard } from '@/components/flow';
import { PhoneSettings } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';
import { contactApi, optOut, signedIn, useContact } from '@/services/contact-role';
import { useSettings } from '@/state/settings';

import { backTo, Page, Unavailable, useGo } from './parts';

export default function Preferences() {
  const t = useT();
  const go = useGo();
  const identity = useContact((s) => s.identity);
  const push = useContact((s) => s.push);
  // Stamped when driver setup is finished, so it tells whether there is anything left to set up.
  const setUpBefore = useSettings((s) => !!s.gentleStartedAt);
  const [ask, setAsk] = useState(false);
  const [failed, setFailed] = useState(false);
  const [driver, setDriver] = useState(false);
  const back = backTo('/contact/inbox');

  if (!contactApi.configured()) return <Unavailable title={t('prefs.title')} onBack={back} />;

  const addDriver = () => {
    const { set } = useSettings.getState();
    set({ role: 'both', onboarded: false });
    go('/consent');
  };
  const useAsDriver = () => {
    useSettings.getState().set({ role: 'both', onboarded: true });
    router.replace('/');
  };

  if (driver) {
    return (
      <Page title={t('prefs.title')} onBack={() => setDriver(false)}>
        <Scene><Car face="ok" height={160} /></Scene>
        <TitleCard title={t('prefs.driverTitle')} copy={t('prefs.driverCopy')}>
          {setUpBefore
            ? <Button title={t('prefs.goDrive')} onPress={useAsDriver} />
            : <Button title={t('prefs.setUp')} onPress={addDriver} />}
        </TitleCard>
      </Page>
    );
  }
  return (
    <Page title={t('prefs.title')} onBack={back}>
      <Scene><PhoneSettings glyph="check" switches={false} /></Scene>
      <Section title={t('prefs.role')}>
        <Row icon="phone" label={t('prefs.phone')} detail={identity?.phone ?? t('common.unknown')} />
        <Row icon="notifications" label={t('prefs.alerts')}
          value={t(!signedIn(identity) ? 'prefs.off' : push === false ? 'prefs.smsOnly' : push ? 'prefs.on' : 'common.unknown')}
          chevron={!!identity} onPress={identity ? () => setAsk(true) : undefined} />
        <Row icon="live" label={t('prefs.alsoDriver')} chevron onPress={() => setDriver(true)} />
      </Section>
      {push === false ? <TitleCard title={t('push.smsOnly')} copy={t('push.smsOnlyCopy')} /> : null}
      {failed ? <TitleCard title={t('prefs.optOutFailed')} copy={t('prefs.optOutFailedCopy')} /> : null}
      {!identity ? (
        <TitleCard title={t('prefs.optedOut')} copy={t('prefs.optedOutCopy')}>
          <Button title={t('prefs.enterCode')} variant="secondary" onPress={() => router.push('/contact/invite')} />
        </TitleCard>
      ) : null}
      {ask ? (
        <ConfirmSheet title={t('prefs.optOutTitle')} copy={t('prefs.optOutCopy')} confirm={t('prefs.optOut')} cancel={t('prefs.keepAlerts')}
          destructive onCancel={() => setAsk(false)}
          onConfirm={() => { setAsk(false); setFailed(false); void optOut().then((done) => setFailed(!done), () => setFailed(true)); }} />
      ) : null}
    </Page>
  );
}
