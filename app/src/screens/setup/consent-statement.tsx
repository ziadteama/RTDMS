import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';
import { relay } from '@/services/relay/client';

/** "What Sahi keeps": shown at consent and in Settings → Privacy. FR-SET-6, FR-ACC-4. */
export function ConsentStatement() {
  const t = useT();
  return (
    <Section title={t('onb.consent.keeps')}>
      <Row label={t('onb.consent.video')} detail={t('onb.consent.videoText')} icon="eye" />
      <Row label={t('onb.consent.trips')} detail={t('onb.consent.tripsText')} icon="phone" />
      <Row label={t('onb.consent.sos')} detail={t(relay.configured() ? 'onb.consent.sosText' : 'onb.consent.sosPhone')} icon="sos" />
    </Section>
  );
}
