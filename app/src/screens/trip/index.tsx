import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState, type ComponentRef } from 'react';
import { Pressable, ScrollView, useWindowDimensions, View } from 'react-native';
import Animated, { cubicBezier, useAnimatedStyle, useReducedMotion, useSharedValue, withSpring } from 'react-native-reanimated';

import { faceFor, type Face } from '@/components/car';
import { Sparkline } from '@/components/charts';
import { Dot } from '@/components/dot';
import { MomentGlyph } from '@/components/drive-path';
import { Row, Section } from '@/components/list';
import { Card, CarStage, PanelStatusBar, RoundIconButton, useInsets } from '@/components/panel';
import { Text } from '@/components/text';
import { useNow } from '@/hooks/use-now';
import { translateReason, useT, type StringKey } from '@/i18n';
import type { AlertPattern } from '@/pi/types';
import { db, useDbQuery } from '@/state/db';
import { CAR_INK, motion, radius, spacing, touch, useTheme } from '@/theme';
import type { Trip, TripEvent } from '@/trips/model';
import { moments as momentsOf, type Moment } from '@/trips/moments';
import { formatDateTime, formatDuration, formatTime } from '@/utils/format';

import { IncidentRows } from '../incident-rows';
import { Scrubber } from './scrubber';

const PATTERNS: Exclude<AlertPattern, 'none'>[] = ['short_beep', 'repeated', 'continuous', 'max'];
/** The cursor counts as "at" an alert within this share of the drive. */
const HIT = 0.03;

function momentFace(m: Moment | null): Face {
  if (!m) return 'ok';
  if (m.pose === 'other') return m.pattern === 'max' ? 'max' : 'ok';
  return faceFor(m.pose === 'away' ? 'distracted' : m.pose, m.pattern);
}

function Stat({ value, label }: { value: string; label: string }) {
  const { colors } = useTheme();
  return (
    <View accessible accessibilityLabel={`${label} ${value}`} style={{ flexGrow: 1, flexBasis: '45%', backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', padding: spacing.gutter, gap: spacing.xs }}>
      <Text variant="metric" selectable>
        {value}
      </Text>
      <Text variant="caption" tone="secondary">
        {label}
      </Text>
    </View>
  );
}

/** Everything saved about the drive, one line each; closed by default because the moments above tell the story. */
function Log({ trip, events }: { trip: Trip; events: TripEvent[] }) {
  const t = useT();
  const { colors } = useTheme();
  const [open, setOpen] = useState(false);
  const label = (e: TripEvent): string => {
    switch (e.kind) {
      case 'alert':
        return t(`pattern.${e.value as AlertPattern}`);
      case 'state':
        return t(`state.${e.value}` as StringKey);
      case 'crash':
        return e.detail ? t('event.crash', { g: e.detail }) : t('event.crashPlain');
      default:
        return t(`event.${e.kind}`);
    }
  };
  const dot = (e: TripEvent) =>
    e.kind === 'alert' ? colors.alert[e.value as AlertPattern] : e.kind === 'crash' || e.kind === 'unresponsive' || e.kind === 'sos' ? colors.alert.max : colors.textTertiary;
  const active = PATTERNS.filter((p) => trip.summary.alerts[p] > 0);
  if (!events.length) return null;
  return (
    <>
      <Section>
        <Row label={t('trip.log')} value={String(events.length)} chevron accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)} />
      </Section>
      {open && active.length > 0 ? (
        <Section title={t('trip.alertsByType')}>
          {active.map((p) => (
            <Row key={p} label={t(`pattern.${p}`)} value={String(trip.summary.alerts[p])} right={<Dot large color={colors.alert[p]} />} />
          ))}
        </Section>
      ) : null}
      {open ? (
        <Section title={t('trip.timeline')}>
          {events.slice(-200).map((e) => (
            <Row key={e.id} label={label(e)} detail={e.kind === 'alert' && e.detail ? e.detail.split(', ').map(translateReason).join(', ') : undefined} value={formatTime(e.t)} right={<Dot color={dot(e)} />} />
          ))}
        </Section>
      ) : null}
    </>
  );
}

/** The drive's own card slides from where it was tapped to its place under the car; the details follow it up. */
function useOpening(from: number | null) {
  const { height } = useWindowDimensions();
  const reduced = useReducedMotion();
  const p = useSharedValue(from === null || reduced ? 1 : 0);
  const [top, setTop] = useState<number | null>(null);
  useEffect(() => {
    if (top !== null) p.set(withSpring(1, motion.openSpring));
  }, [top, p]);
  const start = from === null || top === null ? 0 : from - top;
  return {
    onPathLayout: (y: number) => setTop((was) => was ?? y),
    path: useAnimatedStyle(() => ({ transform: [{ translateY: (1 - p.get()) * start }] })),
    details: useAnimatedStyle(() => ({ transform: [{ translateY: (1 - p.get()) * height * 0.6 }] })),
  };
}

export function TripDetail() {
  const t = useT();
  const { scheme, colors } = useTheme();
  const insets = useInsets();
  const { height } = useWindowDimensions();
  const { id, from } = useLocalSearchParams<{ id: string; from?: string }>();
  const now = useNow();
  const tripId = Number(id);
  const trip = useDbQuery(() => db.getTrip(tripId));
  const events = useDbQuery(() => db.events(tripId));
  const hr = useDbQuery(() => db.hr(tripId));
  const incidents = useDbQuery(() => db.incidents(tripId));
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const opening = useOpening(from === undefined ? null : Number(from));
  const [picked, setPicked] = useState<number | null>(null);
  if (!trip) return null;

  const units = { h: t('common.h'), min: t('common.min'), s: t('live.s') };
  const end = trip.endedAt ?? now;
  const ms = momentsOf(events, trip.startedAt, end);
  // open on the last serious alert: it is what the drive is about
  const worst = ms.reduce<Moment | null>((a, m) => (!a || PATTERNS.indexOf(m.pattern) >= PATTERNS.indexOf(a.pattern) ? m : a), null);
  const at = picked ?? worst?.at ?? 1;
  const hit = ms.reduce<Moment | null>((a, m) => (Math.abs(m.at - at) <= HIT && (!a || Math.abs(m.at - at) < Math.abs(a.at - at)) ? m : a), null);
  const time = formatTime(hit ? hit.t : trip.startedAt + (end - trip.startedAt) * at);
  const atEnd = at >= 0.99;
  const what: [StringKey, string] = hit
    ? [hit.title, t('moment.alarm', { pattern: t(`pattern.${hit.pattern}`) })]
    : at <= 0.01
      ? ['moment.start', t('moment.startWhy')]
      : atEnd
        ? trip.endedAt === null ? ['moment.now', t('moment.nowWhy')] : ['moment.end', t('moment.endWhy')]
        : ['moment.quiet', t('moment.quietWhy')];
  const emergency = hit && hit.pose === 'other' && hit.title !== 'moment.other';
  const heading = t('moment.at', { what: t(what[0]), time });
  const fill = hit ? colors.panel[hit.pattern] : colors.panel.calm;
  const s = trip.summary;
  const bpm = hr.map((h) => h.bpm);

  return (
    <View style={{ flex: 1, backgroundColor: colors.background, padding: spacing.xs, paddingBottom: 0, gap: spacing.xs }}>
      <PanelStatusBar dark={hit ? hit.pattern === 'short_beep' || hit.pattern === 'repeated' : scheme === 'light'} />
      <Animated.View
        style={{
          height: Math.min(262, Math.max(176, height * 0.3)), backgroundColor: fill.bg, borderRadius: radius.lg, borderCurve: 'continuous', paddingTop: insets.top + spacing.xs, paddingBottom: spacing.sm,
          transitionProperty: 'backgroundColor', transitionDuration: motion.base, transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1),
        }}
      >
        <View style={{ flexDirection: 'row', alignItems: 'center', paddingEnd: spacing.gutter, paddingStart: spacing.xs }}>
          <RoundIconButton icon="back" label={t('common.back')} color={fill.fg} onPress={() => router.back()} />
          <Text variant="headline" color={fill.fg} accessibilityRole="header" numberOfLines={1} style={{ flex: 1 }}>
            {formatDateTime(trip.startedAt)}, {formatDuration(end - trip.startedAt, units)}
          </Text>
        </View>
        <CarStage face={momentFace(hit)} tyre={hit ? CAR_INK : undefined} style={{ flex: 1 }} />
      </Animated.View>

      <Animated.View onLayout={(e) => opening.onPathLayout(e.nativeEvent.layout.y)} style={[{ zIndex: 1, backgroundColor: colors.surface, borderRadius: radius.lg, borderCurve: 'continuous', overflow: 'hidden', paddingTop: spacing.xs }, opening.path]}>
        <Scrubber moments={ms} seed={trip.id} at={at} onChange={setPicked} from={formatTime(trip.startedAt)} to={trip.endedAt === null ? t('trips.inProgress') : formatTime(end)} valueText={heading} />
      </Animated.View>

      <Animated.View style={[{ flex: 1 }, opening.details]}>
        <ScrollView ref={scroll} showsVerticalScrollIndicator={false} contentContainerStyle={{ gap: spacing.xs, paddingBottom: insets.bottom + spacing.xl }}>
          <Card style={{ gap: spacing.md }}>
            <View accessibilityLiveRegion="polite" style={{ gap: spacing.xs, minHeight: 84 }}>
              <Text variant="title" style={{ fontSize: 28, lineHeight: 32 }}>
                {heading}
              </Text>
              {emergency ? null : <Text tone="secondary">{what[1]}</Text>}
            </View>
            {ms.length ? (
              <View>
                {ms.map((m) => {
                  const on = hit?.id === m.id;
                  return (
                    <Pressable
                      key={m.id}
                      onPress={() => {
                        setPicked(m.at);
                        scroll.current?.scrollTo({ y: 0, animated: true });
                      }}
                      accessibilityRole="button"
                      accessibilityState={{ selected: on }}
                      accessibilityLabel={`${t(m.title)}, ${formatTime(m.t)}`}
                      style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', gap: 14, minHeight: touch.min + spacing.sm, marginHorizontal: -spacing.md, paddingHorizontal: spacing.md, borderRadius: radius.md, backgroundColor: on || pressed ? colors.surfaceRaised : 'transparent' })}
                    >
                      <MomentGlyph moment={m} />
                      <Text style={{ flex: 1 }}>{t(m.title)}</Text>
                      <Text tone="secondary" style={{ fontVariant: ['tabular-nums'] }}>
                        {formatTime(m.t)}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : null}
          </Card>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs }}>
            <Stat label={t('trip.score')} value={trip.score === null ? '—' : String(trip.score)} />
            <Stat label={t('trip.duration')} value={formatDuration(end - trip.startedAt, units)} />
            {s.longestClosureMs > 0 ? <Stat label={t('trip.longestClosure')} value={`${(s.longestClosureMs / 1000).toFixed(1)} ${t('live.s')}`} /> : null}
            {s.phoneMs > 0 ? <Stat label={t('trip.phoneTime')} value={formatDuration(s.phoneMs, units)} /> : null}
          </View>
          {bpm.length >= 2 ? (
            <Card style={{ gap: spacing.sm }}>
              <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', gap: spacing.md }}>
                <Text variant="label">{t('trip.hrLabel')}</Text>
                <Text tone="secondary" style={{ fontVariant: ['tabular-nums'] }}>
                  {t('trip.bpmRange', { lo: Math.round(Math.min(...bpm)), hi: Math.round(Math.max(...bpm)) })}
                </Text>
              </View>
              <Sparkline points={bpm} />
            </Card>
          ) : null}
          <IncidentRows incidents={incidents} />
          <Log trip={trip} events={events} />
          <Section>
            <Row
              label={t('trip.delete')}
              icon="delete"
              destructive
              onPress={() => {
                db.deleteTrip(trip.id);
                router.back();
              }}
            />
          </Section>
        </ScrollView>
      </Animated.View>
    </View>
  );
}
