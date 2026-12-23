/**
 * Runs the "monitoring isn't working" notice (pi/notice.ts): publishes `useLive.notice` for the Drive
 * screen, says it once by voice when the car is moving, and posts a notification if the app is not on
 * screen. An alarm always wins, and an SOS keeps it quiet: the microphone listens for "I'm OK".
 */
import { AppState } from 'react-native';

import SahiNative from '@modules/sahi-native';
import { gpsLost } from '@/crash/arm-state';
import { t } from '@/i18n';
import { initialNotice, monitoringProblem, stepNotice, type NoticeKind } from '@/pi/notice';
import { LOCK_KMH } from '@/screens/live/use-driving-lock';
import { setLive, useLive } from '@/state/live';

import { speak } from './alerts';
import { END_AFTER_OFFLINE_MS } from './trips';
import { sosRunning } from './unresponsive';

export const NOTICE_NOTIFICATION_ID = 1002;
const TICK_MS = 1000;

export function startNotice(): () => void {
  let state = initialNotice;
  let wasOnline = false;
  let lostAt: number | null = null;
  let posted: NoticeKind | null = null;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const post = (kind: NoticeKind) => {
    posted = kind;
    SahiNative?.notify(NOTICE_NOTIFICATION_ID, 'alerts', t('why.offline'), t(`notice.${kind}`), null);
  };
  const unpost = () => {
    if (posted) SahiNative?.cancel(NOTICE_NOTIFICATION_ID);
    posted = null;
  };

  const update = () => {
    const s = useLive.getState();
    const now = Date.now();
    const online = s.connection === 'online';
    wasOnline ||= online;
    lostAt = online ? null : (lostAt ?? now);
    const alarm = online && s.alert !== null && s.alert.pattern !== 'none';
    const problem = s.calibrating ? null : monitoringProblem(s.status, online, wasOnline);
    const moving = (s.speedKmh ?? 0) > LOCK_KMH && !gpsLost(s.gpsAt, now);
    // Once the trip has ended the unit went off with the car: a later bus ride must not announce it.
    const tripOver = lostAt !== null && now - lostAt >= END_AFTER_OFFLINE_MS;
    const next = stepNotice(state, problem, now, () => moving && !alarm && !tripOver && !sosRunning(now));
    state = next.state;

    if (next.announce && problem) {
      speak(`voice.notice.${problem}`);
      if (AppState.currentState !== 'active') post(problem);
    } else if (!state.kind) unpost();
    else if (posted && posted !== state.kind) post(state.kind); // same id: Android updates the text silently

    // A steady problem sends no store updates over Bluetooth, so tick, but only while there is one.
    if (timer) clearTimeout(timer);
    timer = problem || state.kind ? setTimeout(update, TICK_MS) : null;

    const notice = alarm ? null : state.kind;
    if (notice !== s.notice) setLive({ notice });
  };

  const unsub = useLive.subscribe(update);
  update();
  return () => {
    unsub();
    if (timer) clearTimeout(timer);
    unpost();
    setLive({ notice: null });
  };
}
