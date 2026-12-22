import { useState } from 'react';
import { View } from 'react-native';
import Animated, { cubicBezier, useReducedMotion } from 'react-native-reanimated';
import { useShallow } from 'zustand/react/shallow';

import { faceFor, type Face } from '@/components/car';
import { DemoPicker } from '@/components/demo-picker';
import { HoldButton } from '@/components/hold-button';
import { CarStage, Chip, PanelStatusBar, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { gpsLost } from '@/crash/arm-state';
import { useDemoHold } from '@/demo/hold';
import { translateReason, useT, type StringKey } from '@/i18n';
import { ALERT_PRESENTATION, driverState } from '@/pi/alert';
import { calibrationState } from '@/pi/calibration-state';
import { alertCategory, alertLine } from '@/services/alert-policy';
import { triggerSos } from '@/services/emergency';
import { useLive } from '@/state/live';
import { useSettings, type AlertCategory } from '@/state/settings';
import { CAR_INK, motion, radius, spacing, useTheme, type Fill } from '@/theme';

const EMPTY: string[] = [];
const ALERT_FACE: Record<AlertCategory, Face> = { drowsiness: 'drowsy', distraction: 'away', phone: 'phone', drinking: 'away' };

/** Things the driver must know that are not the state itself. */
export function Notices({ bg, fg, driving, extra = EMPTY }: { bg?: string; fg?: string; driving?: boolean; extra?: string[] }) {
  const t = useT();
  const [picking, setPicking] = useState(false);
  const pick = useDemoHold((s) => s.pick);
  const demo = useSettings((s) => s.demo);
  const unitOnly = useLive((s) => s.connection === 'online' && s.alertSupported === false);
  if (!demo && !unitOnly && extra.length === 0) return null;
  return (
    <View accessibilityRole="alert" style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', gap: spacing.sm }}>
      {extra.map((label) => <Chip key={label} icon="warning" label={label} bg={bg} fg={fg} />)}
      {demo ? <Chip icon="play" label={pick === 'drive' ? t('live.demo') : t('live.demoHeld', { state: t(`demo.${pick}`) })} bg={bg} fg={fg} onPress={driving ? undefined : () => setPicking(true)} /> : null}
      {unitOnly ? <Chip icon="info" label={t('live.unitOnly')} bg={bg} fg={fg} /> : null}
      {picking ? <DemoPicker onClose={() => setPicking(false)} /> : null}
    </View>
  );
}

/**
 * B2 and B3: the one thing a driver reads at a glance. The color is fusion's AlertPattern; nothing
 * is derived from scores on the phone. An alarm is readable on its first frame: color and words
 * change at once and only the car moves. Calming down fades.
 */
function DrivePanel() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const online = useLive((s) => s.connection === 'online');
  const state = useLive((s) => driverState(s.status, s.connection === 'online'));
  const pattern = useLive((s) => (s.connection === 'online' ? (s.alert?.pattern ?? null) : null));
  const reasons = useLive(useShallow((s) => s.alert?.reasons ?? EMPTY));
  const mph = useSettings((s) => s.units === 'mph');
  const speed = useLive((s) => (s.speedKmh === null || gpsLost(s.gpsAt, Date.now()) ? null : Math.round(s.speedKmh * (mph ? 0.621371 : 1))));
  const crashOn = useSettings((s) => s.crashDetection);
  const noGps = useLive((s) => gpsLost(s.gpsAt, Date.now())) && crashOn;
  const noMotion = useLive((s) => s.armReason === 'no_motion');
  const refused = useLive((s) => s.serviceRefused);
  const uncalibrated = useLive((s) => calibrationState(s.status?.drowsiness) === 'notDone');
  const reduced = useReducedMotion();

  const alarm = pattern !== null && pattern !== 'none' ? pattern : null;
  const category = alertCategory(reasons, state);
  const line = alarm ? alertLine(alarm, category, state) : null;
  const calm: Fill = colors.panel.calm;
  const neutral: Fill = { bg: colors.surface, fg: colors.text, fg2: colors.textSecondary };

  let view: { big: StringKey; sub: StringKey; face: Face; fill: Fill };
  if (line) {
    view = {
      big: line.big,
      sub: line.why ?? `pattern.${alarm!}`,
      face: alarm === 'max' ? 'max' : category ? ALERT_FACE[category] : faceFor(state, alarm),
      fill: colors.panel[alarm!],
    };
  } else if (!online) view = { big: 'live.notConnected', sub: 'why.offline', face: 'offline', fill: neutral };
  else if (state === 'noFace') view = { big: 'drive.noFace', sub: 'drive.noFaceSub', face: 'noFace', fill: neutral };
  else if (state === 'starting') view = { big: 'state.starting', sub: 'live.ready.starting', face: 'ok', fill: neutral };
  else if (pattern === null) view = { big: `state.${state}`, sub: 'pattern.unknown', face: faceFor(state, null), fill: neutral };
  else if (noGps) view = { big: 'drive.noGps', sub: 'drive.crashOff', face: 'drive', fill: calm };
  else if (state === 'attentive') view = { big: 'drive.allGood', sub: 'why.attentive', face: 'drive', fill: calm };
  else view = { big: `state.${state}`, sub: 'pattern.none', face: faceFor(state, null), fill: calm };

  const big = t(view.big);
  const sub = line && !line.why && reasons.length ? reasons.map(translateReason).join(', ') : t(view.sub);
  const fill = view.fill;
  // Lost protection stays visible whatever the headline says.
  const extra = [
    refused ? t('drive.refused') : null,
    !crashOn || noMotion ? t('drive.crashOff') : noGps && view.big !== 'drive.noGps' ? t('live.noGps') : null,
    uncalibrated ? t('drive.calibrateLater') : null,
  ].filter((x): x is string => x !== null);

  return (
    <Animated.View
      style={{
        flex: 1,
        backgroundColor: fill.bg,
        borderRadius: radius.lg,
        borderCurve: 'continuous',
        paddingTop: insets.top + spacing.md,
        paddingHorizontal: spacing.md,
        paddingBottom: spacing.xxl,
        gap: spacing.gutter,
        transitionProperty: 'backgroundColor',
        transitionDuration: reduced || alarm ? 0 : motion.base,
        transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1),
      }}
    >
      <PanelStatusBar dark={alarm ? alarm === 'short_beep' || alarm === 'repeated' : scheme === 'light'} />
      <View style={{ alignSelf: 'center', paddingHorizontal: spacing.md, paddingVertical: spacing.xs, borderRadius: radius.full, borderWidth: 1, borderColor: fill.fg }}>
        <Text color={fill.fg} style={{ fontVariant: ['tabular-nums'] }}>
          {speed === null ? t('drive.speedUnknown') : `${speed} ${t(mph ? 'common.mph' : 'common.kmh')}`}
        </Text>
      </View>
      <Notices driving bg="rgba(0,0,0,0.12)" fg={fill.fg} extra={extra} />
      <CarStage face={view.face} tyre={alarm ? CAR_INK : undefined} pulse={alarm !== null && ALERT_PRESENTATION[alarm].pulse} style={{ flex: 1 }} />
      <View
        accessible
        accessibilityRole="summary"
        accessibilityLiveRegion="assertive"
        accessibilityLabel={`${big.replace('\n', ' ')}. ${sub}. ${pattern ? t(`pattern.${pattern}`) : t('pattern.unknown')}`}
        style={{ gap: spacing.md, alignItems: 'center' }}
      >
        <Text variant="state" color={fill.fg} align="center" numberOfLines={3} adjustsFontSizeToFit>
          {big}
        </Text>
        <Text variant="metricSmall" color={alarm ? fill.fg : fill.fg2} align="center">
          {sub}
        </Text>
      </View>
    </Animated.View>
  );
}

export function Driving({ bottom }: { bottom?: number }) {
  const t = useT();
  const { colors } = useTheme();
  const insets = useInsets();
  return (
    <View style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, gap: spacing.xs, paddingBottom: (bottom ?? insets.bottom) + spacing.xs }}>
      <DrivePanel />
      <HoldButton shape="wide" label={t('live.sos')} hint={t('live.sosHint')} shortHint={t('live.sosSeconds')} onComplete={() => triggerSos('manual')} />
    </View>
  );
}

/** The `/driving` route. */
export default function DrivingScreen() {
  return <Driving />;
}
