/** E7: pause, heart rate, retention, export, delete all, and what is kept where. */
import { reloadAppAsync } from 'expo';
import { router } from 'expo-router';
import * as Sharing from 'expo-sharing';
import { useState } from 'react';
import { Alert } from 'react-native';

import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Toggle } from '@/components/controls';
import { Scene, TitleCard } from '@/components/flow';
import { PhoneSettings } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Segmented } from '@/components/segmented';
import { Text } from '@/components/text';
import { t as translate, useT, type StringKey } from '@/i18n';
import { ConsentStatement } from '@/screens/setup/consent-statement';
import { deleteEverything, retryCloudDeletion, sosRunning } from '@/services/privacy';
import { applyRetention, deleteAllTrips, exportData } from '@/services/trips-data';
import { db } from '@/state/db';
import { getPendingDeletion } from '@/state/secure';
import { useSettings, type Settings } from '@/state/settings';

import { Page, useSubview } from './page';

type Sub = 'heart' | 'retention' | 'export';

function HeartRate({ onDone }: { onDone: () => void }) {
  const t = useT();
  const save = useSettings((s) => s.saveTripHeartRate);
  const [ask, setAsk] = useState(false);
  const [note, setNote] = useState<StringKey | null>(null);
  return (
    <>
      <Scene><PhoneSettings glyph="heart" switches={false} /></Scene>
      <TitleCard title={t('privacy.heart')} copy={t('privacy.heartCopy')} />
      <Section footer={t('privacy.saveNote')}>
        <Row label={t('settings.saveHr')} right={<Toggle label={t('settings.saveHr')} value={save} onChange={(v) => useSettings.getState().set({ saveTripHeartRate: v })} />} />
      </Section>
      <TitleCard title={t('privacy.saved')} copy={t('privacy.savedCopy')}>
        <Button title={t('privacy.deleteHeart')} variant="secondary" onPress={() => setAsk(true)} />
        {note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(note)}</Text> : null}
        <Button title={t('alerts.done')} variant="ghost" onPress={onDone} />
      </TitleCard>
      {ask ? (
        <ConfirmSheet title={t('privacy.deleteHeartTitle')} copy={t('privacy.deleteHeartCopy')} confirm={t('privacy.deleteHeart')} destructive
          onCancel={() => setAsk(false)}
          onConfirm={() => {
            setAsk(false);
            if (sosRunning()) return setNote('privacy.sosBlocks');
            try {
              db.deleteHr();
              setNote('privacy.heartDeleted');
            } catch {
              setNote('feedback.failed');
            }
          }} />
      ) : null}
    </>
  );
}

const keepLabel = (v: number | 'untilDeleted') => (v === 'untilDeleted' ? 'privacy.untilDeleted' : (`privacy.days${v}` as StringKey));

function Retention({ onDone }: { onDone: () => void }) {
  const t = useT();
  const [trips, setTrips] = useState(() => useSettings.getState().tripRetention);
  const [clips, setClips] = useState(() => useSettings.getState().clipRetention);
  const choices = <T extends Settings['tripRetention'] | Settings['clipRetention']>(values: T[]) =>
    values.map((v) => ({ value: String(v), label: t(keepLabel(v)) }));
  const parse = (v: string) => (v === 'untilDeleted' ? v : Number(v));
  const [ask, setAsk] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  return (
    <>
      <Scene><PhoneSettings glyph="clock" switches={false} /></Scene>
      <TitleCard title={t('privacy.keep')} copy={t('privacy.keepCopy')} />
      <Section>
        <Segmented label={t('tab.trips')} value={String(trips)} options={choices<Settings['tripRetention']>([30, 90, 'untilDeleted'])}
          onChange={(v) => setTrips(parse(v) as Settings['tripRetention'])} />
      </Section>
      <Section>
        <Segmented label={t('privacy.clips')} value={String(clips)} options={choices<Settings['clipRetention']>([7, 30, 'untilDeleted'])}
          onChange={(v) => setClips(parse(v) as Settings['clipRetention'])} />
      </Section>
      {/* Applied on Done, so a slip of the finger deletes nothing. */}
      <TitleCard title={t('privacy.keepApply')}>
        <Button title={t('alerts.done')} onPress={() => {
          useSettings.getState().set({ tripRetention: trips, clipRetention: clips });
          applyRetention();
          onDone();
        }} />
        <Button title={t('privacy.deleteTrips')} variant="ghost" onPress={() => setAsk(true)} />
        {note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{note}</Text> : null}
      </TitleCard>
      {ask ? (
        <ConfirmSheet title={t('privacy.deleteTripsTitle')} copy={t('privacy.deleteTripsCopy')} confirm={t('privacy.deleteTrips')} destructive
          onCancel={() => setAsk(false)}
          onConfirm={() => {
            setAsk(false);
            try {
              const { kept } = deleteAllTrips();
              setNote(t(kept ? 'privacy.tripsKept' : 'privacy.tripsDeleted'));
            } catch {
              setNote(t('feedback.failed'));
            }
          }} />
      ) : null}
    </>
  );
}

function Export() {
  const t = useT();
  const [note, setNote] = useState<StringKey | null>(null);
  const share = async () => {
    setNote(null);
    try {
      await Sharing.shareAsync(exportData(), { mimeType: 'application/json' });
    } catch {
      setNote('privacy.exportFailed');
    }
  };
  return (
    <>
      <TitleCard title={t('privacy.export')} copy={t('privacy.exportCopy')} />
      <Section title={t('privacy.included')}>
        <Row icon="trips" label={t('tab.trips')} detail={t('privacy.includedTrips')} />
        <Row icon="settings" label={t('settings.title')} detail={t('privacy.includedSettings')} />
      </Section>
      <Section title={t('privacy.separate')}>
        <Row icon="play" label={t('privacy.clips')} detail={t('privacy.separateClips')} />
        <Row icon="heart" label={t('privacy.heart')} detail={t('privacy.separateHeart')} />
      </Section>
      <TitleCard title={t('privacy.exportReady')}>
        <Button title={t('privacy.createExport')} onPress={() => void share()} />
        {note ? <Text accessibilityRole="alert" accessibilityLiveRegion="polite">{t(note)}</Text> : null}
        <Button title={t('privacy.shareClip')} variant="secondary" onPress={() => router.push('/trips/clips')} />
      </TitleCard>
    </>
  );
}

const restart = () => void reloadAppAsync('all data deleted');

/** What the deletion could not finish is said before the app starts again. */
function report(cloudPending: boolean, unitKept: boolean) {
  const t = translate;
  if (!cloudPending && !unitKept) return restart();
  const retry = () => void retryCloudDeletion().then((done) => report(!done, unitKept));
  Alert.alert(t('privacy.deletedPhone'),
    [cloudPending ? t('privacy.cloudPending') : null, unitKept ? t('privacy.unitKept') : null].filter(Boolean).join(' '),
    [...(cloudPending ? [{ text: t('common.retry'), onPress: retry }] : []), { text: t('common.dismiss'), onPress: restart }],
    { cancelable: false });
}

export default function Privacy() {
  const t = useT();
  const paused = useSettings((s) => s.paused);
  const [sub, setSub] = useSubview<Sub>();
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<StringKey | null>(null);
  const [pending, setPending] = useState(() => getPendingDeletion().length > 0);
  const done = () => setSub(null);

  const deleteAll = async () => {
    setAsk(false);
    setBusy(true);
    try {
      const result = await deleteEverything();
      if (result.state === 'blocked') setNote('privacy.sosBlocks');
      else report(result.cloudPending, result.unitKept);
    } catch {
      setNote('privacy.deleteFailed');
    }
    setBusy(false);
  };

  if (sub) {
    return (
      <Page title={t('settings.privacy')} onBack={done}>
        {sub === 'heart' ? <HeartRate onDone={done} /> : sub === 'retention' ? <Retention onDone={done} /> : <Export />}
      </Page>
    );
  }
  return (
    <Page title={t('settings.privacy')}>
      <Section title={t('privacy.choices')}>
        <Row icon="pause" label={t('settings.pause')} detail={t('privacy.pauseCopy')}
          right={<Toggle label={t('settings.pause')} value={paused} onChange={(v) => useSettings.getState().set({ paused: v })} />} />
        <Row icon="heart" label={t('privacy.heart')} detail={t('privacy.heartSub')} chevron onPress={() => setSub('heart')} />
        <Row icon="restart" label={t('privacy.keep')} detail={t('privacy.keepSub')} chevron onPress={() => setSub('retention')} />
        <Row icon="download" label={t('privacy.export')} chevron onPress={() => setSub('export')} />
        <Row icon="delete" label={t('privacy.deleteAll')} destructive disabled={busy}
          onPress={() => (sosRunning() ? setNote('privacy.sosBlocks') : (setNote(null), setAsk(true)))} />
      </Section>
      {busy ? <TitleCard title={t('privacy.deleting')} /> : null}
      {note ? <TitleCard title={t(note)} /> : null}
      {pending ? (
        <TitleCard title={t('privacy.pendingTitle')} copy={t('privacy.cloudPending')}>
          <Button title={t('common.retry')} onPress={() => void retryCloudDeletion().then((ok) => setPending(!ok))} />
        </TitleCard>
      ) : null}
      <ConsentStatement />
      <TitleCard title={t('privacy.where')} copy={t('privacy.whereCopy')} />
      {ask ? (
        <ConfirmSheet title={t('privacy.deleteTitle')} copy={t('privacy.deleteCopy')} confirm={t('privacy.deleteAll')} cancel={t('privacy.keepData')}
          destructive onConfirm={() => void deleteAll()} onCancel={() => setAsk(false)} />
      ) : null}
    </Page>
  );
}
