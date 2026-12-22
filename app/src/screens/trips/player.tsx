/** D8 (and D9's sheet). One incident clip: on the unit, downloading, or saved on this phone. */
import { useEvent } from 'expo';
import { router, Stack, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as Sharing from 'expo-sharing';
import { VideoView, useVideoPlayer } from 'expo-video';
import { useCallback, useState } from 'react';
import { View } from 'react-native';

import { Button } from '@/components/button';
import { ConfirmSheet } from '@/components/choice-sheet';
import { Scene, TitleCard } from '@/components/flow';
import { FilmStrip } from '@/components/illustrations';
import { Card } from '@/components/panel';
import { ProgressBar } from '@/components/progress-bar';
import { Text } from '@/components/text';
import { useTripsDemo } from '@/demo/trips';
import { t } from '@/i18n';
import { useDrivingLock } from '@/screens/drive/use-driving-lock';
import { cancelDownload, deleteDownload, downloadClip, pauseDownload, reconcileClips, stateOf, syncClips, useClipProblems, usePollPending } from '@/services/clips';
import { pi } from '@/services/pi';
import { db, useDbQuery } from '@/state/db';
import type { Clip } from '@/state/db-api';
import { radius, spacing, useTheme } from '@/theme';

import { clipKind, clipSize, clipTime, clipWhen, mb } from './clip-info';
import { LinkRow, ListCard, Page } from './parts';
import { Scrubber } from './scrubber';

/**
 * The unit keeps up to 15 s before the impact and 10 s after it. A shorter clip is taken to have
 * lost its start, so the impact stays 10 s before the end.
 */
const AFTER_S = 10;
const FULL_S = 25;

const toClips = () => router.dismissTo('/trips/clips');

function Video({ source, moving }: { source: string | number; moving: boolean }) {
  const { colors } = useTheme();
  const player = useVideoPlayer(source, (p) => {
    p.timeUpdateEventInterval = 0.25;
    p.loop = false;
  });
  const { currentTime } = useEvent(player, 'timeUpdate', { currentTime: 0, currentLiveTimestamp: null, currentOffsetFromLive: null, bufferedPosition: 0 });
  const { status } = useEvent(player, 'statusChange', { status: player.status });
  const { isPlaying } = useEvent(player, 'playingChange', { isPlaying: player.playing });
  // no video while driving
  if (moving && isPlaying) player.pause();
  if (status === 'error') return <TitleCard title={t('player.noVideo')} />;

  const span = player.duration > 0 ? player.duration : FULL_S;
  const before = Math.max(0, span - AFTER_S);
  const position = Math.round(currentTime - before);
  const seconds = t('player.seconds', { n: position });
  return (
    <Card style={{ gap: spacing.md, paddingHorizontal: spacing.md }}>
      <View style={{ aspectRatio: 4 / 3, borderRadius: radius.md, overflow: 'hidden', backgroundColor: colors.surfaceRaised }}>
        <VideoView player={player} style={{ flex: 1 }} nativeControls={false} contentFit="contain" />
      </View>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <Text variant="caption">{t('player.position')}</Text>
        <Text variant="caption" style={{ fontVariant: ['tabular-nums'] }}>{seconds}</Text>
      </View>
      <Scrubber
        at={Math.min(1, Math.max(0, currentTime / span))}
        onChange={(at) => player.seekBy(at * span - player.currentTime)}
        stops={[before / span]}
        edge={0.04}
        span={0.92}
        label={t('player.position')}
        valueText={seconds}
        from={t('player.before', { n: Math.round(before) })}
        to={t('player.after')}
      />
      {/* 0 s is the impact */}
      <Text variant="caption" tone="secondary" style={{ marginStart: `${(0.04 + 0.92 * (before / span)) * 100}%`, transform: [{ translateX: -spacing.xl }] }}>
        {t('player.impact')}
      </Text>
      <Button
        title={t(isPlaying ? 'player.stop' : 'player.play')}
        icon={isPlaying ? 'pause' : 'resume'}
        variant="secondary"
        disabled={moving}
        onPress={() => (isPlaying ? player.pause() : player.play())}
      />
    </Card>
  );
}

function Saved({ clip, demo, share, remove }: { clip: Clip; demo: boolean; share?: boolean; remove?: boolean }) {
  const moving = useDrivingLock();
  const [sheet, setSheet] = useState<'share' | 'delete' | null>(share ? 'share' : remove ? 'delete' : null);
  const [note, setNote] = useState<'player.kept' | 'share.failed' | null>(null);
  const asset = demo ? pi().clip(clip.incidentId) : null;
  const source = asset && 'asset' in asset ? asset.asset : clip.path;
  const close = () => setSheet(null);
  return (
    <>
      <TitleCard title={clipKind(clip)} copy={`${clipWhen(clip)} · ${t('clips.at.downloaded')}`} />
      {source === null ? <TitleCard title={t('player.noVideo')} /> : <Video source={source} moving={moving} />}
      {demo ? (
        <Card><Text tone="secondary">{t('clips.demo')}</Text></Card>
      ) : (
        <ListCard>
          <LinkRow icon="play" label={t('player.share')} onPress={moving ? undefined : () => setSheet('share')} />
          <LinkRow icon="delete" label={t('player.delete')} onPress={() => setSheet('delete')} />
        </ListCard>
      )}
      {note ? <Card><Text accessibilityRole="alert">{t(note)}</Text></Card> : null}
      {sheet === 'share' && !demo ? (
        // asked every time: nothing leaves the phone without this yes
        <ConfirmSheet
          title={t('share.title')}
          copy={t('share.copy')}
          confirm={t('share.agree')}
          cancel={t('share.keep')}
          onCancel={close}
          onConfirm={() => {
            close();
            setNote(null);
            if (clip.path === null || moving) return;
            Sharing.shareAsync(clip.path, { mimeType: 'video/mp4' }).catch(() => setNote('share.failed'));
          }}
        />
      ) : null}
      {sheet === 'delete' && !demo ? (
        <ConfirmSheet
          title={t('player.deleteTitle')}
          copy={t('player.deleteCopy')}
          confirm={t('player.delete')}
          cancel={t('player.keep')}
          destructive
          onCancel={close}
          onConfirm={() => {
            close();
            if (deleteDownload(clip.incidentId)) toClips();
            else setNote('player.kept');
          }}
        />
      ) : null}
    </>
  );
}

function Remote({ clip, demo }: { clip: Clip; demo: boolean }) {
  const problem = useClipProblems((s) => s[clip.incidentId]);
  const id = clip.incidentId;
  const total = clip.size;
  const percent = total ? (clip.downloaded / total) * 100 : null;
  const amount = total === null ? null : { done: mb(clip.downloaded), total: mb(total) };
  const download = () => { if (!demo) void downloadClip(id); };
  const caption = `${clipKind(clip)} · ${clipTime(clip)}`;
  const trouble = problem ? <Text accessibilityRole="alert">{t(`problem.${problem}`)}</Text> : null;
  const busy = clip.state === 'downloading';
  if (busy || clip.state === 'paused') {
    return (
      <>
        <Scene caption={caption}><FilmStrip glyph={busy ? 'update' : 'pause'} /></Scene>
        <TitleCard title={t(busy ? 'player.downloading' : 'player.paused')} copy={busy ? t('player.near') : amount ? t('player.of.saved', amount) : undefined}>
          <ProgressBar label={t(busy ? 'player.progress' : 'player.paused')} value={percent} />
          {busy && amount ? <Text>{t('player.of', amount)}</Text> : null}
          {trouble}
          {busy ? (
            <Button title={t('player.pause')} onPress={() => pauseDownload(id)} />
          ) : (
            <Button title={t('player.resume')} onPress={download} />
          )}
          <Button title={t('player.cancel')} variant="secondary" onPress={() => cancelDownload(id)} />
          <Button title={t('clips.back')} variant="ghost" onPress={toClips} />
        </TitleCard>
      </>
    );
  }
  return (
    <>
      <Scene><FilmStrip glyph="update" /></Scene>
      <TitleCard title={t('player.at', { kind: clipKind(clip), time: clipTime(clip) })} copy={`${clipWhen(clip)} · ${clipSize(clip)} · ${t('clips.at.unit')}`}>
        <Text tone="secondary">{t('player.toPlay')}</Text>
        {trouble}
        {demo ? <Text tone="secondary">{t('clips.demo')}</Text> : <Button title={t('player.download')} onPress={download} />}
      </TitleCard>
    </>
  );
}

/** `id` is "pi:<unit incident id>", or the number of an incident stored on this phone. */
export default function Player({ share }: { share?: boolean }) {
  const { id, remove } = useLocalSearchParams<{ id: string; remove?: string }>();
  const demo = useTripsDemo();
  const local = useDbQuery(() => (id.startsWith('pi:') ? null : db.getIncident(Number(id))));
  const unitId = id.startsWith('pi:') ? id.slice(3) : (local?.piId ?? null);
  const stored = useDbQuery(() => db.clips().find((c) => c.incidentId === unitId));
  const clip = demo?.find((c) => c.incidentId === unitId) ?? stored;
  usePollPending(demo ? [] : [clip]);
  useFocusEffect(
    useCallback(() => {
      reconcileClips();
      void syncClips();
    }, []),
  );

  const state = clip ? stateOf(clip) : 'unavailable';
  let body;
  if (!clip || state === 'unavailable' || state === 'unknown' || state === 'pending') {
    // no video is a normal answer, not a failed download
    const [title, copy] = state === 'pending'
      ? (['player.pending', 'player.pendingCopy'] as const)
      : state === 'unknown'
        ? (['player.unknown', 'player.unknownCopy'] as const)
        : (['player.noVideo', 'player.noVideoCopy'] as const);
    body = (
      <>
        <Scene><FilmStrip glyph={state === 'pending' ? 'clock' : undefined} /></Scene>
        <TitleCard title={t(title)} copy={t(copy)}>
          <Button title={t('clips.back')} onPress={toClips} />
        </TitleCard>
      </>
    );
  } else if (clip.state === 'expired') {
    body = (
      <>
        <Scene><FilmStrip glyph="update" /></Scene>
        <TitleCard title={t('clips.expired')} copy={t('clips.expiredCopy')}>
          <Button title={t('clips.back')} onPress={toClips} />
        </TitleCard>
      </>
    );
  } else if (clip.state === 'downloaded') {
    body = <Saved key={clip.incidentId} clip={clip} demo={!!demo} share={share} remove={remove === '1'} />;
  } else body = <Remote clip={clip} demo={!!demo} />;

  return (
    <>
      <Stack.Screen options={{ headerShown: false }} />
      <Page title={t('player.title')}>{body}</Page>
    </>
  );
}
