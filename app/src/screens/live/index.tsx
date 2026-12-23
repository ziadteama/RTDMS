import { useKeepAwake } from 'expo-keep-awake';
import { router, useIsFocused } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, useWindowDimensions, View } from 'react-native';
import Animated, { cubicBezier } from 'react-native-reanimated';
import { useShallow } from 'zustand/react/shallow';

import { useTabBar } from '@/components/app-tabs';
import { faceFor } from '@/components/car';
import { DemoPicker } from '@/components/demo-picker';
import { HoldButton } from '@/components/hold-button';
import { Icon, type IconName } from '@/components/icon';
import { CarStage, Chip, PanelStatusBar, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { TripCard } from '@/components/trip-card';
import { gpsLost } from '@/crash/arm-state';
import { useDemoHold } from '@/demo/hold';
import { useNow } from '@/hooks/use-now';
import { translateReason, useT, type StringKey } from '@/i18n';
import { ALERT_PRESENTATION, driverState, type DriverState } from '@/pi/alert';
import { calibrationState } from '@/pi/calibration-state';
import type { NoticeKind } from '@/pi/notice';
import { triggerSos } from '@/services/emergency';
import { db, useDbQuery } from '@/state/db';
import { useLive } from '@/state/live';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { CAR_INK, motion, radius, spacing, TAB_BAR, useTheme, type Fill } from '@/theme';
import { weeklyTrend } from '@/trips/score';

import { instruction } from './instruction';
import { useDrivingLock } from './use-driving-lock';

const EMPTY: string[] = [];
const KMH_TO_MPH = 0.621371;

function useDriverState() {
  return useLive((s) => driverState(s.status, s.connection === 'online'));
}

/** The car must not look attentive while nobody is watching. */
const noticeState = (state: DriverState, notice: NoticeKind | null): DriverState =>
  notice ? (notice === 'unit' ? 'offline' : 'noFace') : state;

/** Things the driver must know that are not the state itself. */
function Notices({ bg, fg }: { bg?: string; fg?: string }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const pick = useDemoHold((s) => s.pick);
  const demo = useSettings((s) => s.demo);
  const crashOn = useSettings((s) => s.crashDetection);
  const unitOnly = useLive((s) => s.connection === 'online' && s.alertSupported === false);
  const noGps = useLive((s) => s.connection === 'online' && gpsLost(s.gpsAt, Date.now())) && crashOn;
  if (!demo && !unitOnly && !noGps) return null;
  return (
    <View accessibilityRole="alert" style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm }}>
      {demo ? <Chip icon="play" label={pick === 'drive' ? t('live.demo') : t('live.demoHeld', { state: t(`demo.${pick}`) })} bg={bg} fg={fg} onPress={() => setPicking(true)} /> : null}
      {unitOnly ? <Chip icon="info" label={t('live.unitOnly')} bg={bg} fg={fg} /> : null}
      {noGps ? <Chip icon="gps" label={t('live.noGps')} bg={bg} fg={fg} /> : null}
      {picking ? <DemoPicker onClose={() => setPicking(false)} /> : null}
    </View>
  );
}

/* ---------- driving ---------- */

function Tile({ value, unit }: { value: string; unit: string }) {
  const { colors } = useTheme();
  return (
    <View
      accessible
      accessibilityLabel={`${value} ${unit}`}
      style={{ flex: 1, minHeight: 100, flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', alignContent: 'center', justifyContent: 'center', columnGap: spacing.sm, backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous' }}
    >
      <Text variant="figure">{value}</Text>
      <Text tone="secondary">{unit}</Text>
    </View>
  );
}

function DriveTiles() {
  const t = useT();
  const units = useSettings((s) => s.units);
  const kmh = useLive((s) => (s.speedKmh === null ? null : Math.round(s.speedKmh)));
  const startedAt = useDbQuery(() => db.openTrip()?.startedAt ?? null);
  const now = useNow(5000);
  if (kmh === null && startedAt === null) return null;
  return (
    <View style={{ flexDirection: 'row', gap: spacing.xs }}>
      {kmh !== null ? <Tile value={String(units === 'mph' ? Math.round(kmh * KMH_TO_MPH) : kmh)} unit={t(units === 'mph' ? 'common.mph' : 'common.kmh')} /> : null}
      {startedAt !== null ? <Tile value={String(Math.max(0, Math.floor((now - startedAt) / 60_000)))} unit={t('live.minutes')} /> : null}
    </View>
  );
}

/**
 * The one thing a driver reads at a glance. The color is fusion's AlertPattern and the car's face is
 * the Pi's driver state; neither is derived on the phone. An alarm is readable on its first frame:
 * color and words change at once and only the car moves. Calming down fades.
 */
function DrivePanel() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { width } = useWindowDimensions();
  const state = useDriverState();
  const pattern = useLive((s) => s.alert?.pattern ?? null);
  const reasons = useLive(useShallow((s) => s.alert?.reasons ?? EMPTY));
  const calibration = useLive((s) => calibrationState(s.status?.drowsiness));
  const notice = useLive((s) => s.notice);
  const known = pattern !== null && state !== 'offline';
  const say = known ? instruction(pattern, state) : null;
  const alarm = known && pattern !== 'none' ? pattern : null;
  const fill: Fill = alarm ? colors.panel[alarm] : { bg: colors.surface, fg: colors.text, fg2: colors.textSecondary };

  const big = say ? t(say.big) : notice ? t(`notice.${notice}`) : t(state === 'offline' ? 'live.notConnected' : `state.${state}`);
  const sub = say
    ? say.why ? t(say.why) : reasons.map(translateReason).join(', ') || t(`pattern.${pattern!}`)
    : notice || state === 'offline' ? t('why.offline')
    : !known ? t('pattern.unknown')
    : calibration === 'notDone' ? t('live.calibrate')
    : state === 'attentive' ? t('why.attentive')
    : state === 'noFace' ? t('why.noFace')
    : t('pattern.none');
  const bigSize = Math.min(60, width * 0.15);

  return (
    <Animated.View
      style={{
        flex: 1,
        backgroundColor: fill.bg,
        borderRadius: radius.lg,
        borderCurve: 'continuous',
        paddingTop: insets.top + spacing.md,
        paddingHorizontal: spacing.gutter,
        paddingBottom: spacing.xxl,
        gap: spacing.md,
        transitionProperty: 'backgroundColor',
        transitionDuration: alarm ? 0 : motion.base,
        transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1),
      }}
    >
      <PanelStatusBar dark={alarm ? alarm === 'short_beep' || alarm === 'repeated' : scheme === 'light'} />
      <Notices bg={alarm ? 'rgba(0,0,0,0.12)' : undefined} fg={fill.fg} />
      <CarStage face={faceFor(noticeState(state, notice), pattern)} tyre={alarm ? CAR_INK : undefined} pulse={alarm !== null && ALERT_PRESENTATION[alarm].pulse} style={{ flex: 1 }} />
      <View
        accessible
        accessibilityRole="summary"
        accessibilityLiveRegion="assertive"
        accessibilityLabel={`${big.replace('\n', ' ')}. ${sub}.${notice && !alarm ? '' : ` ${known ? t(`pattern.${pattern}`) : t('pattern.unknown')}`}`}
        style={{ gap: spacing.md, alignItems: 'center' }}
      >
        <Text variant="state" color={fill.fg} align="center" style={{ fontSize: bigSize, lineHeight: bigSize * 1.03, paddingBottom: bigSize * 0.15, marginBottom: -bigSize * 0.15 }} numberOfLines={3} adjustsFontSizeToFit>
          {big}
        </Text>
        <Text variant="metricSmall" color={alarm ? fill.fg : fill.fg2} align="center">
          {sub}
        </Text>
      </View>
    </Animated.View>
  );
}

function Driving({ alarm, bottom }: { alarm: boolean; bottom: number }) {
  const t = useT();
  const { colors } = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, gap: spacing.xs, paddingBottom: bottom + spacing.xs }}>
      <DrivePanel />
      {alarm ? null : <DriveTiles />}
      <HoldButton shape="wide" label={t('live.sos')} hint={t('live.sosHint')} shortHint={t('live.sosSeconds')} onComplete={() => triggerSos('manual')} />
    </View>
  );
}

/* ---------- parked ---------- */

function RoundControl({ icon, label, onPress, selected }: { icon: IconName; label: string; onPress: () => void; selected?: boolean }) {
  const { colors } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={selected === undefined ? undefined : { selected }}
      style={({ pressed }) => ({ width: 92, alignItems: 'center', gap: spacing.sm, opacity: pressed ? 0.7 : 1 })}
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

function parkedCopy(o: { paused: boolean; btOff: boolean; connection: string; state: string; calibrated: boolean; notice: NoticeKind | null }): [StringKey, StringKey] {
  if (o.paused) return ['banner.paused', 'live.paused.sub'];
  if (o.connection !== 'online') {
    if (o.btOff) return ['banner.btOff', 'banner.btOffHint'];
    return o.connection === 'connecting' ? ['live.connecting', 'live.connecting.sub'] : ['live.offline', 'banner.offlineHint'];
  }
  if (o.state === 'starting') return ['live.ready', 'live.ready.starting'];
  if (o.notice === 'camera' || o.notice === 'covered') return ['why.offline', `notice.${o.notice}`];
  if (!o.calibrated) return ['live.ready', 'live.ready.calibrate'];
  if (o.notice === 'setup') return ['why.offline', 'notice.setup'];
  if (o.notice === 'eyes') return ['live.ready', 'notice.eyes'];
  return ['live.ready', o.state === 'noFace' ? 'live.ready.noFace' : 'live.ready.seen'];
}

function ParkedPanel() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { height } = useWindowDimensions();
  const paused = useSettings((s) => s.paused);
  const demo = useSettings((s) => s.demo);
  const connection = useLive((s) => s.connection);
  const btOff = useLive((s) => s.btOff) && !demo;
  const state = useDriverState();
  const calibration = useLive((s) => calibrationState(s.status?.drowsiness));
  const notice = useLive((s) => s.notice);
  const online = connection === 'online';
  const [big, sub] = parkedCopy({ paused, btOff, connection, state, calibrated: calibration !== 'notDone', notice });
  const face = paused ? 'paused' : !online ? 'offline' : notice ? 'noFace' : state === 'attentive' ? 'ok' : faceFor(state, null);

  return (
    <View style={{ backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top + spacing.md, paddingBottom: spacing.gutter, paddingHorizontal: spacing.lg, gap: spacing.md, alignItems: 'center' }}>
      <PanelStatusBar dark={scheme === 'light'} />
      {/* pausing also stops the link, so its state says nothing then */}
      {paused ? null : <Chip label={t(online ? 'live.connected' : 'live.notConnected')} dot={online ? colors.path.low : colors.textTertiary} />}
      <View accessible accessibilityRole="summary" accessibilityLiveRegion="polite" style={{ gap: spacing.xs }}>
        <Text variant="title" align="center">
          {t(big)}
        </Text>
        <Text tone="secondary" align="center">
          {sub.startsWith('notice.') ? `${t(sub)}.` : t(sub)}
        </Text>
      </View>
      {paused ? null : <Notices />}
      <CarStage face={face} style={{ alignSelf: 'stretch', height: Math.min(236, Math.max(158, height * 0.26)) }} />
      <View style={{ flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'center', gap: spacing.md, marginTop: spacing.sm }}>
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
      style={({ pressed }) => ({ flex: 1, backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', padding: spacing.gutter, gap: spacing.sm, justifyContent: 'space-between', opacity: pressed ? 0.85 : 1 })}
    >
      <Text variant="label" color={fill.fg}>
        {label}
      </Text>
      <Text variant="figure" color={fill.fg}>
        {value}
      </Text>
    </Pressable>
  );
}

function Parked() {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  const now = useNow(60_000);
  const trips = useDbQuery(() => db.listTrips());
  const contacts = useSecure((s) => s.contacts.length);
  const last = trips.find((x) => x.endedAt !== null);
  const week = weeklyTrend(trips, now, 1)[0]?.score ?? null;
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: colors.background }}
      showsVerticalScrollIndicator={false}
      contentContainerStyle={{ padding: spacing.xs, gap: spacing.xs, paddingBottom: insets.bottom + TAB_BAR.space }}
    >
      <ParkedPanel />
      {last ? <TripCard trip={last} /> : null}
      <View style={{ flexDirection: 'row', gap: spacing.xs }}>
        <FactTile fill={colors.tile.strong} label={t('live.thisWeek')} value={week === null ? '—' : String(week)} onPress={() => router.navigate('/trips')} />
        <FactTile fill={colors.tile.soft} label={t('live.contacts')} value={String(contacts)} onPress={() => router.push('/contacts')} />
      </View>
    </ScrollView>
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
  const alarm = useLive((s) => s.connection === 'online' && s.alert !== null && s.alert.pattern !== 'none');
  const stale = useLive((s) => gpsLost(s.gpsAt, Date.now()));
  // With a stale speed the phone may already be parked: give the tabs back instead of trapping the driver here.
  const hideTabs = locked && !paused && !stale;

  useEffect(() => {
    useTabBar.setState({ hidden: hideTabs && focused });
    return () => useTabBar.setState({ hidden: false });
  }, [hideTabs, focused]);

  if (!paused && (locked || alarm)) return <Driving alarm={alarm} bottom={hideTabs ? insets.bottom : insets.bottom + TAB_BAR.space} />;
  return <Parked />;
}
