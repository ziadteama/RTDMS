// C3, FR-SOS-6: what happened to the "I'm OK" texts.
import { Redirect, router } from 'expo-router';

import { Button } from '@/components/button';
import { GuidedPage, Scene, TitleCard } from '@/components/flow';
import { Envelope, type GlyphName } from '@/components/illustrations';
import { useT } from '@/i18n';
import { sendAllClear } from '@/services/emergency';

import { toDrive, useSos } from './use-sos';

export default function AllClear() {
  const t = useT();
  const row = useSos();
  if (!row?.cleared) return <Redirect href="/sos/delivery" />;

  const targets = row.contacts.filter((c) => c.clear);
  // An SOS still in flight decides its contact's all clear when its result arrives.
  const deciding = row.contacts.some((c) => !c.clear && c.state === 'SUBMITTING');
  const failed = targets.filter((c) => c.clear === 'FAILED');
  const sending = deciding || targets.some((c) => c.clear === 'QUEUED' || c.clear === 'SUBMITTING');
  const [glyph, title, copy]: [GlyphName, string, string] =
    row.demo ? ['minus', t('sos.demoDone'), t('sos.demoNote')]
      : failed.length ? ['failed', t('clear.failed'), t('clear.failedSub', { names: failed.map((c) => c.name).join(', ') })]
        : sending ? ['clock', t('clear.sending'), t(targets.some((c) => c.clear === 'QUEUED') ? 'clear.waitingSignal' : 'clear.sendingSub')]
          : targets.some((c) => c.clear === 'UNKNOWN') ? ['unknown', t('clear.unknown'), t('sos.unknownSub')]
            : targets.length ? ['sent', t('clear.sent'), t('clear.sentSub')]
              : ['minus', t('clear.none'), t('clear.noneSub')];
  const back = () => (router.canGoBack() ? router.back() : router.replace('/sos/delivery'));

  return (
    <GuidedPage title={t('clear.title')} onBack={back}>
      <Scene><Envelope glyph={glyph} /></Scene>
      <TitleCard title={title} copy={copy}>
        {failed.length ? <Button title={t('clear.again')} size="lg" onPress={() => sendAllClear(row.uuid)} /> : null}
        {failed.length ? <Button title={t('sos.callHelp')} variant="ghost" onPress={() => router.push('/sos/call')} /> : null}
        {!sending || failed.length
          ? <Button title={t('clear.done')} variant={failed.length ? 'ghost' : 'primary'} onPress={toDrive} /> : null}
      </TitleCard>
    </GuidedPage>
  );
}
