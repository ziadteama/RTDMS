import { useKeepAwake } from 'expo-keep-awake';
import { router, useIsFocused, type Href } from 'expo-router';
import { useEffect } from 'react';
import { Pressable, ScrollView, useWindowDimensions, View } from 'react-native';

import { useTabBar } from '@/components/app-tabs';
import { faceFor, type Face } from '@/components/car';
import { HoldButton } from '@/components/hold-button';
import { Icon, type IconName } from '@/components/icon';
import { Row, Section } from '@/components/list';
import { CarStage, Chip, PanelStatusBar, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { TripCard } from '@/components/trip-card';
import { gpsLost } from '@/crash/arm-state';
import { useNow } from '@/hooks/use-now';
import { useT, type StringKey } from '@/i18n';
import { driverState } from '@/pi/alert';
import { calibrationState } from '@/pi/calibration-state';
import { useNeedsPairing } from '@/services/ble-link';
import { activeContacts } from '@/services/contact';
import { useUnitMayAlert } from '@/services/pause-sync';
import { triggerSos } from '@/services/emergency';
import { lastDriveHasGap } from '@/services/monitor-status';
import { driveView, type DriveView } from '@/services/monitor-view';
import { db, useDbQuery } from '@/state/db';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { radius, spacing, TAB_BAR, useTheme, type Fill } from '@/theme';
import { weeklyTrend } from '@/trips/score';

import { Driving, Notices } from './driving';
import { useDrivingLock } from './use-driving-lock';

/* ---------- parked ---------- */

function RoundControl({ icon, label, onPress, selected }: { icon: IconName; label: string; onPress: () => void; selected?: boolean }) {
  const { colors } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={selected === undefined ? undefined : { selected }}
      style={({ pressed }) => ({ width: 76, alignItems: 'center', gap: spacing.sm, opacity: pressed ? 0.7 : 1 })}
    >
      <View style={{ width: 68, height: 68, borderRadius: radius.full, backgroundColor: colors.surfaceRaised, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name={icon} size={28} />
      </View>
      <Text variant="caption" tone="secondary" align="center">
        {label}
      </Text>
    </Pressable>
  );
}

type ParkedView = Exclude<DriveView, 'sos' | 'alert'>;
type FixRow = { label: StringKey; detail?: StringKey; icon: IconName; to: Href };

const PROTECTION: FixRow = { label: 'drive.check', icon: 'check', to: '/health' };

/** B1: headline, sentence, car face and the one row that helps, for each state. */
const PARKED: Record<ParkedView, { title: StringKey; copy: StringKey; face?: Face; fix?: FixRow }> = {
  ready: { title: 'live.ready', copy: 'live.ready.seen' },
  starting: { title: 'live.ready', copy: 'live.ready.starting', face: 'ok' },
  connecting: { title: 'live.connecting', copy: 'live.connecting.sub', face: 'offline' },
  offline: { title: 'live.offline', copy: 'banner.offlineHint', face: 'offline' },
  btOff: { title: 'banner.btOff', copy: 'banner.btOffHint', face: 'offline' },
  noFace: { title: 'drive.noFaceParked', copy: 'drive.noFaceParkedSub', face: 'noFace', fix: { label: 'drive.checkCamera', icon: 'eye', to: '/health' } },
  calibrate: { title: 'drive.calibrate', copy: 'drive.calibrateSub', face: 'ok', fix: { label: 'drive.startCalibration', icon: 'calibrate', to: '/calibrate' } },
  paused: { title: 'banner.paused', copy: 'live.paused.sub', face: 'paused' },
  noGps: { title: 'drive.crashOff', copy: 'drive.noGpsSub', face: 'ok', fix: { label: 'drive.openArea', detail: 'drive.openAreaSub', icon: 'gps', to: '/health' } },
  refused: { title: 'drive.refused', copy: 'drive.refusedSub', face: 'ok', fix: { label: 'drive.keepRunning', detail: 'drive.keepRunningSub', icon: 'settings', to: '/keep-running' } },
  gap: { title: 'drive.gap', copy: 'drive.gapSub', face: 'ok', fix: { label: 'drive.keepRunning', detail: 'drive.keepRunningSub', icon: 'settings', to: '/keep-running' } },
};

/** "On" only when the detector can really arm once moving. */
function useCrashRow(): FixRow {
  const enabled = useSettings((s) => s.crashDetection);
  const paused = useSettings((s) => s.paused);
  const reason = useLive((s) => (gpsLost(s.gpsAt, Date.now()) ? 'no_gps' : s.armReason));
  const off = !enabled || paused ? 'drive.crashDisabled' : reason === 'no_gps' ? 'drive.crashNoGps' : reason === 'no_motion' ? 'drive.crashNoMotion' : null;
  return off
    ? { label: 'drive.crashOff', detail: off, icon: 'crash', to: '/health' }
    : { label: 'drive.crashOn', detail: 'drive.crashOnSub', icon: 'crash', to: '/health' };
}

function ParkedPanel({ view }: { view: ParkedView }) {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { height } = useWindowDimensions();
  const paused = view === 'paused';
  const unitMayAlert = useUnitMayAlert();
  const online = useLive((s) => s.connection === 'online');
  const connecting = view === 'connecting';
  const state = useLive((s) => driverState(s.status, s.connection === 'online'));
  const spec = PARKED[view];
  const face = spec.face ?? (state === 'attentive' ? 'ok' : faceFor(state, null));

  return (
    <View style={{ backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top + spacing.md, paddingBottom: spacing.lg, paddingHorizontal: spacing.xl, gap: spacing.sm, alignItems: 'center' }}>
      <PanelStatusBar dark={scheme === 'light'} />
      {/* a pause stops the live data, so the connection state says nothing then */}
      {paused ? null : (
        <Chip label={t(connecting ? 'drive.connecting' : online ? 'live.connected' : 'live.notConnected')} dot={online ? colors.path.low : colors.textTertiary} />
      )}
      <View accessible accessibilityRole="summary" accessibilityLiveRegion="polite" style={{ gap: spacing.xs }}>
        <Text variant="title" align="center">
          {t(spec.title)}
        </Text>
        <Text tone="secondary" align="center">
          {t(paused && unitMayAlert ? 'live.paused.unitOn' : spec.copy)}
        </Text>
      </View>
      {paused ? null : <Notices />}
      <CarStage face={face} style={{ alignSelf: 'stretch', height: Math.min(150, Math.max(120, height * 0.2)) }} />
      <View style={{ flexDirection: 'row', alignSelf: 'stretch', alignItems: 'flex-end', justifyContent: 'space-between', gap: spacing.sm }}>
        <RoundControl icon="calibrate" label={t('live.calibrateShort')} onPress={() => router.push('/calibrate')} />
        <HoldButton shape="round" label={t('live.sosShort')} hint={t('live.sosHint')} onComplete={() => triggerSos('manual')} />
        <RoundControl
          icon={paused ? 'resume' : 'pauseBars'}
          label={t(paused ? 'live.resume' : 'live.pause')}
          selected={paused}
          onPress={() => useSettings.getState().set({ paused: !paused })}
        />
      </View>
    </View>
  );
}

function FactTile({ fill, value, label, onPress }: { fill: Fill; value: string; label: string; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`${label}: ${value}`}
      style={({ pressed }) => ({ flex: 1, minHeight: 68, backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', paddingHorizontal: spacing.lg, paddingVertical: spacing.sm, justifyContent: 'space-between', opacity: pressed ? 0.85 : 1 })}
    >
      <Text variant="caption" color={fill.fg}>
        {label}
      </Text>
      <Text variant="title" color={fill.fg}>
        {value}
      </Text>
    </Pressable>
  );
}

function Parked({ view }: { view: ParkedView }) {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  const now = useNow(60_000);
  const trips = useDbQuery(() => db.listTrips());
  const contactsUnavailable = useSecure((s) => s.contactsUnavailable);
  const saved = useSecure((s) => s.contacts);
  const contacts = useDbQuery(() => activeContacts(saved).length);
  const needsPairing = useNeedsPairing();
  const crash = useCrashRow();
  const last = trips.find((x) => x.endedAt !== null);
  const week = weeklyTrend(trips, now, 1)[0]?.score ?? null;
  let fix = PARKED[view].fix ?? PROTECTION;
  if (view === 'ready') fix = crash;
  // Without the unit the phone's own protection is the point: say what it really does.
  if (view === 'offline') fix = { ...PROTECTION, detail: crash.label === 'drive.crashOn' ? 'drive.phoneStillDetects' : 'drive.phoneCrashOff' };
  // A unit that refuses this phone is the one thing to fix first.
  if (needsPairing) fix = { label: 'unit.pairAgainRow', icon: 'bluetooth', to: '/pair' };
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.background }}
      showsVerticalScrollIndicator={false}
      contentContainerStyle={{ padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + TAB_BAR.space }}
    >
      <ParkedPanel view={view} />
      <Section>
        <Row icon={fix.icon} label={t(fix.label)} detail={fix.detail ? t(fix.detail) : undefined} chevron onPress={() => router.push(fix.to)} />
      </Section>
      {last ? <TripCard trip={last} /> : null}
      <View style={{ flexDirection: 'row', gap: spacing.xs }}>
        <FactTile fill={colors.tile.strong} label={t('live.thisWeek')} value={week === null ? '—' : String(week)} onPress={() => router.push('/trips/coaching')} />
        <FactTile fill={colors.tile.soft} label={t('live.contacts')} value={contactsUnavailable ? t('health.contactsUnreadable') : String(contacts)} onPress={() => router.push('/contacts')} />
      </View>
    </ScrollView>
  );
}

function useParkedView(): DriveView {
  const paused = useSettings((s) => s.paused);
  const demo = useSettings((s) => s.demo);
  const crashOn = useSettings((s) => s.crashDetection);
  const gap = useDbQuery(() => lastDriveHasGap());
  // Returns a string, so a poll that changes nothing visible does not re-render (NFR-7).
  return useLive((s) =>
    driveView({
      sos: false, // an active SOS owns the whole app (app/_layout)
      paused,
      serviceRefused: s.serviceRefused,
      connection: s.connection,
      btOff: s.btOff && !demo,
      state: driverState(s.status, s.connection === 'online'),
      pattern: s.alert?.pattern ?? null,
      calibrationNeeded: calibrationState(s.status?.drowsiness) === 'notDone',
      noGps: crashOn && gpsLost(s.gpsAt, Date.now()),
      gap,
    }),
  );
}

/**
 * Parked: status, controls and the last drive. Moving, or any alarm at any speed: one panel to read
 * at a glance. A missing GPS speed must never hide an alarm, so the alarm alone is enough.
 */
export function Live() {
  useKeepAwake(undefined, { suppressDeactivateWarnings: true }); // Android rejects deactivate once the activity is gone
  const insets = useInsets();
  const focused = useIsFocused();
  const locked = useDrivingLock();
  const paused = useSettings((s) => s.paused);
  const view = useParkedView();
  const hideTabs = locked;

  useEffect(() => {
    useTabBar.setState({ hidden: hideTabs && focused });
    return () => useTabBar.setState({ hidden: false });
  }, [hideTabs, focused]);

  if (!paused && (locked || view === 'alert')) return <Driving bottom={hideTabs ? insets.bottom : insets.bottom + TAB_BAR.space} />;
  return <Parked view={view === 'alert' || view === 'sos' ? 'ready' : view} />;
}
