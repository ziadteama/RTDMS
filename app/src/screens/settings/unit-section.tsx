/** E2, unit in reach: what can be done with it. */
import { router } from 'expo-router';

import { Row, Section } from '@/components/list';
import { calibrationState } from '@/pi/calibration-state';
import { useT } from '@/i18n';
import { useLive } from '@/state/live';
import { useTheme } from '@/theme';

export function UnitSection({ onForget }: { onForget?: () => void }) {
  const t = useT();
  const { colors } = useTheme();
  const online = useLive((s) => s.connection === 'online');
  const link = useLive((s) => s.link);
  const btOff = useLive((s) => s.btOff);
  const calibration = useLive((s) => calibrationState(s.status?.drowsiness));
  return (
    <Section title={t('settings.unit')}>
      <Row
        icon="check"
        label={t('settings.status')}
        value={online ? t(link === 'ble' ? 'settings.viaBluetooth' : link === 'http' ? 'settings.viaWifi' : 'settings.connected') : btOff ? t('banner.btOff') : t('settings.notConnected')}
        valueColor={online ? colors.alert.none : undefined}
      />
      <Row icon="calibrate" label={t('settings.calibrate')} detail={t('settings.calibrateDetail')} value={t(`cal.state.${calibration}`)}
        chevron disabled={!online} onPress={() => router.push('/calibrate')} />
      <Row icon="download" label={t('settings.update')} chevron onPress={() => router.push('/settings/update')} />
      <Row icon="bluetooth" label={t('settings.connectOther')} chevron onPress={() => router.push('/pair')} />
      <Row icon="delete" label={t('settings.forget')} destructive onPress={onForget} />
    </Section>
  );
}
