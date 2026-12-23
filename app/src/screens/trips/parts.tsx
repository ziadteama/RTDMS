/** What the trip screens share: the page, rows, the drive path with its gaps, and the reason text. */
import { router } from 'expo-router';
import type { ReactNode } from 'react';
import { Pressable, View } from 'react-native';

import { DrivePath, MomentGlyph, PATH_EDGE, PATH_HEIGHT, PATH_SPAN } from '@/components/drive-path';
import { GuidedPage } from '@/components/flow';
import { Icon, type IconName } from '@/components/icon';
import { Card, PanelStatusBar, RoundIconButton, useInsets } from '@/components/panel';
import { ScoreRing } from '@/components/score-ring';
import { Text } from '@/components/text';
import { t, type StringKey } from '@/i18n';
import { db, useDbQuery } from '@/state/db';
import { radius, spacing, touch, useTheme } from '@/theme';
import type { Trip } from '@/trips/model';
import { gapsOf, moments as momentsOf, type Gap, type Moment } from '@/trips/moments';
import type { ScoreDeduction } from '@/trips/score';
import { formatDateTime, formatDuration, formatTime } from '@/utils/format';

export const back = () => (router.canGoBack() ? router.back() : router.replace('/trips'));

export function Page({ title, children }: { title: string; children: ReactNode }) {
  return <GuidedPage title={title} onBack={back}>{children}</GuidedPage>;
}

/** The page header alone, for screens whose whole body is a virtualised list. */
export function ListPage({ title, onBack, children }: { title: string; onBack?: () => void; children: ReactNode }) {
  const { colors, scheme } = useTheme();
  const insets = useInsets();
  return (
    <View style={{ flex: 1, backgroundColor: colors.background, paddingTop: insets.top }}>
      <PanelStatusBar dark={scheme === 'light'} />
      <View style={{ flexDirection: 'row', alignItems: 'center', minHeight: touch.min, paddingLeft: onBack ? spacing.xs : spacing.md, paddingRight: spacing.md }}>
        {onBack ? <RoundIconButton icon="back" label={t('common.back')} onPress={onBack} color={colors.onInk} /> : null}
        <Text variant="headline" accessibilityRole="header" color={colors.onInk} style={{ flex: 1 }}>{title}</Text>
      </View>
      {children}
    </View>
  );
}

export function useTrip(id: number) {
  const trip = useDbQuery(() => db.getTrip(id));
  const events = useDbQuery(() => db.events(id));
  const monitoring = useDbQuery(() => db.monitoring(id));
  const end = trip ? (trip.endedAt ?? trip.startedAt + trip.summary.onlineS * 1000) : 0;
  const moments = trip ? momentsOf(events, trip.startedAt, end) : [];
  const alerts = moments.filter(isAlert);
  const emergencies = moments.filter((m) => !isAlert(m));
  const gaps = gapsOf(events, monitoring);
  const wrong = new Set(events.filter((e) => e.disputed).map((e) => e.id));
  const deductions = (trip?.deductions ?? []) as ScoreDeduction[];
  return { trip, events, end, moments, alerts, emergencies, gaps, wrong, deductions };
}

export const isAlert = (m: Moment) => !['moment.crash', 'moment.sos', 'moment.unresponsive'].includes(m.title);

export const duration = (ms: number) => formatDuration(ms, { h: t('common.h'), min: t('common.min'), s: t('live.s') });

export const alertCount = (n: number) => (n === 0 ? t('trips.noAlerts') : n === 1 ? t('trips.alertsOne') : t('trips.alerts', { n }));

/** "Tue 22 Dec · 17:13–17:59 · 46 min" */
export const tripDates = (trip: Trip, end: number) => `${formatDateTime(trip.startedAt)}–${formatTime(end)} · ${duration(end - trip.startedAt)}`;

/** The plain reason, with the measurement when there is one. */
export function reasonText(moment: Pick<Moment, 'pose'>, deduction?: ScoreDeduction): string {
  const value = (m: 'duration' | 'eyeClosure') => deduction?.evidence.find((e) => e.measure === m && e.value >= 1)?.value;
  const pose = moment.pose;
  const n = value(pose === 'drowsy' ? 'eyeClosure' : 'duration');
  if (pose === 'other') return t('evidence.other');
  if (n === undefined) return t(`evidence.${pose}`);
  return t(pose === 'drowsy' ? 'evidence.closedFor' : pose === 'away' ? 'evidence.awayFor' : 'evidence.phoneFor', { n });
}

/** A tappable line in a card. */
export function LinkRow({ label, detail, value, icon, left, onPress, selected }: {
  label: string;
  detail?: string;
  value?: string;
  icon?: IconName;
  left?: ReactNode;
  onPress?: () => void;
  selected?: boolean;
}) {
  const { colors } = useTheme();
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : 'text'}
      accessibilityLabel={[label, detail, value].filter(Boolean).join(', ')}
      accessibilityState={selected === undefined ? undefined : { selected }}
      style={({ pressed }) => ({
        flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: touch.min, paddingVertical: spacing.sm,
        paddingHorizontal: spacing.sm, borderRadius: radius.md, backgroundColor: pressed || selected ? colors.surfaceRaised : 'transparent',
      })}
    >
      {left ?? (icon ? <Icon name={icon} size={22} color={colors.textSecondary} /> : null)}
      <View style={{ flex: 1, gap: spacing.xxs }}>
        <Text variant={detail ? 'label' : 'body'}>{label}</Text>
        {detail ? <Text variant="caption" tone="secondary">{detail}</Text> : null}
      </View>
      {value ? <Text tone="secondary" style={{ fontVariant: ['tabular-nums'] }}>{value}</Text> : null}
      {onPress ? <Icon name="chevron" size={16} color={colors.textTertiary} /> : null}
    </Pressable>
  );
}

export function ListCard({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <Card style={{ gap: spacing.xs, paddingHorizontal: spacing.md }}>
      {title ? <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.sm }}>{title}</Text> : null}
      {children}
    </Card>
  );
}

export function EventRow({ moment, detail, points, onPress, selected }: {
  moment: Moment;
  detail?: string;
  points?: number;
  onPress?: () => void;
  selected?: boolean;
}) {
  return (
    <LinkRow
      left={<MomentGlyph moment={moment} />}
      label={t(moment.title)}
      detail={detail}
      value={points === undefined ? formatTime(moment.t) : `${formatTime(moment.t)}  ${points === 0 ? '0' : `−${points}`}`}
      onPress={onPress}
      selected={selected}
    />
  );
}

/** The shared drive path, with the stretches Sahi was not watching marked on it. */
export function TripPath({ moments, gaps, startedAt, end, seed, cursor }: {
  moments: Moment[];
  gaps: Gap[];
  startedAt: number;
  end: number;
  seed: number;
  cursor?: number;
}) {
  const { colors } = useTheme();
  const span = Math.max(1, end - startedAt);
  const left = (at: number) => `${(PATH_EDGE + PATH_SPAN * Math.min(1, Math.max(0, at))) * 100}%` as const;
  return (
    <View>
      <DrivePath moments={moments} seed={seed} />
      {gaps.map((g) => (
        // a dashed stretch over the path: not watched, so nothing is claimed about it
        <View key={g.from} testID="path-gap" pointerEvents="none" style={{
          position: 'absolute', top: spacing.xl, start: left((g.from - startedAt) / span),
          width: `${PATH_SPAN * Math.min(1, Math.max(0.02, (g.to - g.from) / span)) * 100}%`,
          borderTopWidth: spacing.xs, borderStyle: 'dashed', borderColor: colors.textSecondary,
        }} />
      ))}
      {cursor === undefined ? null : (
        <View pointerEvents="none" style={{ position: 'absolute', top: spacing.xs, height: PATH_HEIGHT - spacing.sm, width: 2, marginStart: -1, start: left(cursor), backgroundColor: colors.path.line }} />
      )}
    </View>
  );
}

export function Summary({ title, detail, score, children }: { title: string; detail: string; score: number | null; children?: ReactNode }) {
  return (
    <Card style={{ paddingHorizontal: 0, gap: spacing.sm }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.gutter }}>
        <View style={{ flex: 1, gap: spacing.xs }}>
          <Text variant="title" accessibilityRole="header">{title}</Text>
          <Text variant="caption" tone="secondary">{detail}</Text>
        </View>
        <ScoreRing score={score} />
      </View>
      {children}
    </Card>
  );
}

export const Coach = ({ title, copy, children }: { title: StringKey; copy: string; children?: ReactNode }) => (
  <Card style={{ gap: spacing.xs }}>
    <Text variant="headline" accessibilityRole="header">{t(title)}</Text>
    <Text tone="secondary">{copy}</Text>
    {children}
  </Card>
);
