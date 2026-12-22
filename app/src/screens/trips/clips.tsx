/** D7. The clip library. */
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { FlatList, View } from 'react-native';

import { Button } from '@/components/button';
import { TitleCard } from '@/components/flow';
import { Icon } from '@/components/icon';
import { DashboardUnit, FilmStrip } from '@/components/illustrations';
import { Card, useInsets } from '@/components/panel';
import { ProgressBar } from '@/components/progress-bar';
import { Text } from '@/components/text';
import { useTripsDemo } from '@/demo/trips';
import { t } from '@/i18n';
import { isFull, reconcileClips, stateOf, syncClips, useClipProblems, usedMB, usePollPending, type SyncResult } from '@/services/clips';
import { db, useDbQuery } from '@/state/db';
import type { Clip } from '@/state/db-api';
import { useSettings } from '@/state/settings';
import { radius, spacing, touch, useTheme } from '@/theme';

import { clipKind, clipSize, clipTime } from './clip-info';
import { back, LinkRow, ListPage } from './parts';

type Item = { day: string } | { clip: Clip };

const open = (clip: Clip, remove?: boolean) =>
  router.push({ pathname: '/incident/[id]', params: { id: `pi:${clip.incidentId}`, ...(remove ? { remove: '1' } : {}) } });

function Thumb({ clip }: { clip: Clip }) {
  const { colors } = useTheme();
  return (
    <View style={{ width: touch.huge, height: touch.large, borderRadius: radius.sm, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.surfaceRaised }}>
      <Icon name={clip.state === 'downloaded' ? 'play' : 'download'} color={colors.textSecondary} />
    </View>
  );
}

function ClipRow({ clip, detail, remove }: { clip: Clip; detail?: string; remove?: boolean }) {
  return (
    <Card style={{ paddingVertical: spacing.sm, paddingHorizontal: spacing.md }}>
      <LinkRow
        left={<Thumb clip={clip} />}
        label={t('clips.row', { kind: clipKind(clip), time: clipTime(clip) })}
        detail={detail ?? (['unknown', 'pending', 'unavailable'].includes(clip.state) ? t(`clips.at.${stateOf(clip)}`) : `${clipSize(clip)} · ${t(`clips.at.${stateOf(clip)}`)}`)}
        onPress={() => open(clip, remove)}
      />
    </Card>
  );
}

const dayOf = (clip: Clip) =>
  clip.eventTime === null ? t('common.unknown') : new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long' }).format(clip.eventTime);

/** Date headings in front of the clips, which arrive newest first. */
function byDay(clips: Clip[]): Item[] {
  return clips.flatMap((clip, i) => (i && dayOf(clips[i - 1]!) === dayOf(clip) ? [{ clip }] : [{ day: dayOf(clip) }, { clip }]));
}

export default function Clips() {
  const insets = useInsets();
  const demo = useTripsDemo();
  const stored = useDbQuery(() => db.clips());
  const clips = demo ?? stored;
  const limitMB = useSettings((s) => s.clipLimitMB);
  const blocked = useClipProblems((s) => Object.values(s).includes('full'));
  const [link, setLink] = useState<SyncResult>('ok');
  const reachable = link === 'ok';
  useFocusEffect(
    useCallback(() => {
      reconcileClips();
      let live = true;
      void syncClips().then((result) => live && setLink(result));
      return () => { live = false; };
    }, []),
  );

  usePollPending(demo ? [] : clips);
  const onPhone = clips.filter((c) => c.state === 'downloaded' || c.downloaded > 0);
  const full = isFull(clips, limitMB) || blocked;
  const shown = !reachable || full ? onPhone : clips;
  const used = usedMB(clips);

  const header = !reachable ? (
    <TitleCard title={t('clips.unreachable')} copy={t(link === 'pair' ? 'problem.pair' : 'clips.unreachableCopy')}>
      <DashboardUnit mode="minus" />
      <Button title={t('clips.check')} onPress={() => router.push('/settings/unit')} />
    </TitleCard>
  ) : full ? (
    <TitleCard title={t('storage.full')} copy={t('clips.fullCopy')}>
      <FilmStrip />
      <ProgressBar label={t('storage.full')} value={100} />
    </TitleCard>
  ) : !clips.length ? (
    <TitleCard title={t('clips.none')} copy={t('clips.after')}>
      <FilmStrip />
    </TitleCard>
  ) : (
    <Card style={{ gap: spacing.sm }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: spacing.sm }}>
        <Text variant="headline" accessibilityRole="header">{t('storage.title')}</Text>
        <Text variant="caption" tone="secondary">{t('storage.usage', { usedMB: used, limitMB })}</Text>
      </View>
      <ProgressBar label={t('storage.title')} value={used} max={limitMB} />
      <Text tone="secondary">{t('clips.after')}</Text>
    </Card>
  );

  return (
    <ListPage title={t('clips.title')} onBack={back}>
      <FlatList
        data={!reachable || full ? [...(shown.length ? [{ day: t('clips.onPhone') }] : []), ...shown.map((clip) => ({ clip }))] : byDay(shown)}
        keyExtractor={(item) => ('day' in item ? item.day : item.clip.incidentId)}
        ListHeaderComponent={header}
        contentContainerStyle={{ gap: spacing.xs, padding: spacing.xs, paddingBottom: insets.bottom + spacing.xl }}
        renderItem={({ item }) =>
          'day' in item ? (
            <Text variant="headline" accessibilityRole="header" style={{ paddingHorizontal: spacing.gutter, paddingTop: spacing.sm }}>{item.day}</Text>
          ) : (
            <ClipRow clip={item.clip} remove={full} detail={full ? `${clipSize(item.clip)} · ${t('clips.deleteThis')}` : undefined} />
          )
        }
      />
    </ListPage>
  );
}
