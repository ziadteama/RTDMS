import { router, useFocusEffect, type Href } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, AppState, Linking, View } from 'react-native';

import SahiNative from '@modules/sahi-native';
import { Car } from '@/components/car';
import { GuidedPage, Scene, TitleCard } from '@/components/flow';
import type { IconName } from '@/components/icon';
import { DashboardUnit } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { Card } from '@/components/panel';
import { Text } from '@/components/text';
import { gpsLost } from '@/crash/arm-state';
import { useNow } from '@/hooks/use-now';
import { useT } from '@/i18n';
import { driverState } from '@/pi/alert';
import { calibrationState } from '@/pi/calibration-state';
import { parseHealth } from '@/pi/parse';
import type { PiHealth } from '@/pi/types';
import { activeContacts } from '@/services/contact';
import { useUnitMayAlert } from '@/services/pause-sync';
import { permission, type PermissionKey } from '@/services/permissions';
import { pi } from '@/services/pi';
import { useDbQuery } from '@/state/db';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { spacing, useTheme } from '@/theme';

import { healthProblems, type Fix, type Problem } from './health-problems';

const ROUTES: Partial<Record<Fix, Href>> = {
  keepRunning: '/keep-running',
  emergency: '/settings/emergency',
  contacts: '/contacts',
  calibrate: '/calibrate',
  update: '/settings/update',
  unit: '/settings/unit',
};
const ICONS: Record<Fix, IconName> = {
  resume: 'resume', keepRunning: 'settings', permissions: 'check', emergency: 'crash', contacts: 'person',
  calibrate: 'calibrate', update: 'restart', unit: 'camera', recheck: 'restart',
};

type Checked = { online: boolean; health: PiHealth | null; missing: PermissionKey[]; batteryRestricted: boolean; exactAlarmsDenied: boolean };

async function check(online: boolean): Promise<Checked> {
  useSecure.getState().reloadContacts();
  const keys: PermissionKey[] = ['location', 'notifications', 'sms', ...(useSettings.getState().bleName ? (['bluetooth'] as const) : [])];
  const states = await Promise.all(keys.map((k) => permission(k, false).catch(() => 'denied' as const)));
  const health = online ? await pi().get('/health', 3000).then(parseHealth, () => null) : null;
  return {
    online,
    health,
    missing: keys.filter((_, i) => states[i] === 'denied' || states[i] === 'undetermined'),
    exactAlarmsDenied: SahiNative?.exactAlarmsAllowed?.() === false,
    batteryRestricted: SahiNative?.batteryUnrestricted?.() === false,
  };
}

export default function Health() {
  const t = useT();
  const { colors } = useTheme();
  const online = useLive((s) => s.connection === 'online');
  const [checked, setChecked] = useState<Checked | null>(null);
  const [asked, setAsked] = useState(0);
  const recheck = useCallback(() => {
    setChecked(null);
    setAsked((n) => n + 1);
  }, []);

  useFocusEffect(recheck);
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => { if (state === 'active') recheck(); });
    return () => sub.remove();
  }, [recheck]);
  useEffect(() => {
    let alive = true;
    void check(online).then((result) => { if (alive) setChecked(result); });
    return () => { alive = false; };
  }, [asked, online]);

  const now = useNow(5000);
  const paused = useSettings((s) => s.paused);
  const unitMayAlert = useUnitMayAlert();
  const crashEnabled = useSettings((s) => s.crashDetection);
  const gpsFresh = useLive((s) => !gpsLost(s.gpsAt, Math.max(now, Date.now())));
  const motionOk = useLive((s) => s.armReason !== 'no_motion');
  const serviceRefused = useLive((s) => s.serviceRefused);
  const seesFace = useLive((s) => driverState(s.status, s.connection === 'online') !== 'noFace');
  const calibrationNeeded = useLive((s) => calibrationState(s.status?.drowsiness) === 'notDone');
  const contactsUnavailable = useSecure((s) => s.contactsUnavailable);
  const saved = useSecure((s) => s.contacts);
  const contacts = useDbQuery(() => activeContacts(saved).length);

  const run = async (fix: Fix) => {
    const to = ROUTES[fix];
    if (to) return router.push(to);
    if (fix === 'resume') useSettings.getState().set({ paused: false });
    if (fix === 'permissions') {
      for (const key of checked?.missing ?? [])
        if ((await permission(key, true)) !== 'granted') {
          await Linking.openSettings();
          break;
        }
    }
    recheck();
  };

  const row = (p: Problem) => (
    <Row key={p.title + p.detail} icon={ICONS[p.fix]} label={t(p.title)} detail={t(p.detail)} chevron onPress={() => void run(p.fix)} />
  );
  // A result from before the unit came or went is not a check of what is there now.
  const current = checked?.online === online ? checked : null;
  const problems = checked && current
    ? healthProblems({
        paused, unitMayAlert, online, health: checked.health, seesFace, calibrationNeeded, crashEnabled, gpsFresh, motionOk, serviceRefused,
        batteryRestricted: checked.batteryRestricted, permissionsMissing: checked.missing.length > 0, contacts, contactsUnavailable, exactAlarmsDenied: checked.exactAlarmsDenied,
      })
    : [];
  const phoneCanDetect = crashEnabled && !paused && gpsFresh && motionOk && !serviceRefused && !checked?.missing.includes('location');

  return (
    <GuidedPage title={t('drive.page.health')} onBack={() => router.back()}>
      {!current ? (
        <>
          <Scene><DashboardUnit mode="clock" /></Scene>
          <TitleCard title={t('health.checking')} copy={t('health.checkingSub')}>
            <ActivityIndicator color={colors.text} accessibilityLabel={t('health.checking')} />
          </TitleCard>
        </>
      ) : !online ? (
        <>
          <Scene><DashboardUnit mode="minus" /></Scene>
          <TitleCard title={t('live.notConnected')} copy={t(phoneCanDetect ? 'health.offlineArmed' : 'health.offlineOff')} />
          <Section title={t('health.youCan')}>
            <Row icon="camera" label={t('health.checkUnit')} detail={t('health.checkUnitSub')} chevron onPress={() => router.push('/settings/unit')} />
            <Row icon="crash" label={t('health.checkCrash')} detail={t('health.checkCrashSub')} chevron onPress={() => router.push('/settings/emergency')} />
          </Section>
          {problems.length ? <Section title={t('health.attention')}>{problems.map(row)}</Section> : null}
        </>
      ) : problems.length ? (
        <>
          <TitleCard title={t('health.before')} copy={t('health.justNow')} />
          <Section title={t('health.attention')}>{problems.map(row)}</Section>
        </>
      ) : (
        <>
          <Card style={{ flexDirection: 'row', alignItems: 'center' }}>
            <View style={{ flex: 1, gap: spacing.xs }}>
              <Text variant="title" accessibilityRole="header">{t('live.ready')}</Text>
              <Text tone="secondary">{t('health.justNow')}</Text>
            </View>
            <Car face="ok" height={84} />
          </Card>
          <Section title={t('health.protection')}>
            <Row icon="camera" label={t('live.connected')} detail={t('health.ready')} chevron onPress={() => router.push('/settings/unit')} />
            <Row icon="eye" label={t('health.seesYou')} detail={t('health.ready')} chevron onPress={() => router.push('/calibrate')} />
            <Row icon="calibrate" label={t('health.calibrated')} detail={t('health.ready')} chevron onPress={() => router.push('/calibrate')} />
            <Row icon="crash" label={t('drive.crashOn')} detail={t('health.arms')} chevron onPress={() => router.push('/settings/emergency')} />
            <Row icon="person" label={t('health.contactsSet')} detail={t(contacts === 1 ? 'health.oneContact' : 'health.contactCount', { n: contacts })} chevron onPress={() => router.push('/contacts')} />
            <Row icon="check" label={t('health.permissionsOk')} detail={t('health.ready')} chevron onPress={() => void Linking.openSettings()} />
          </Section>
        </>
      )}
    </GuidedPage>
  );
}
