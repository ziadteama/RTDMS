import { router } from 'expo-router';

import { Row, Section } from '@/components/list';
import { useT } from '@/i18n';
import { useTheme } from '@/theme';
import type { Incident } from '@/trips/model';
import { formatDateTime } from '@/utils/format';

/** Crashes and SOS calls, in the Trips tab (with dates) and inside one trip. */
export function IncidentRows({ incidents, dated }: { incidents: Incident[]; dated?: boolean }) {
  const t = useT();
  const { colors } = useTheme();
  if (!incidents.length) return null;
  return (
    <Section title={t('trip.incidents')}>
      {incidents.map((i) => (
        <Row
          key={i.id}
          icon={i.kind === 'crash' ? 'crash' : 'sos'}
          iconColor={colors.alert.continuous}
          label={i.kind === 'crash' ? i.gPeak ? t('event.crash', { g: i.gPeak }) : t('event.crashPlain') : t(i.kind === 'unresponsive' ? 'event.unresponsive' : 'event.sos')}
          detail={`${dated ? `${formatDateTime(i.t)} · ` : ''}${t(`incident.outcome.${i.outcome}`)}`}
          chevron
          onPress={() => router.push({ pathname: '/incident/[id]', params: { id: String(i.id) } })}
        />
      ))}
    </Section>
  );
}
