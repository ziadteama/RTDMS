/**
 * The crash alarm on the SOS countdown: siren at full alarm volume, torch strobe, the screen over
 * the lock screen (all native), and a voice check. With the voice check the siren pauses every
 * SIREN_MS, the phone asks "Are you OK?" on the alarm stream and listens for LISTEN_MS; a short
 * "I'm OK" cancels like the button. Without a microphone grant there is only the siren.
 */
import SahiNative from '@modules/sahi-native';
import { t } from '@/i18n';

import { isOkPhrase } from './voice-ok';

export const FIRST_SIREN_MS = 3000;
export const SIREN_MS = 8000;
export const LISTEN_MS = 4000;

type Native = NonNullable<typeof SahiNative>;
type Options = {
  voiceCheck: boolean;
  secondsLeft: () => number;
  onOk: () => void;
  native?: Native | null;
  sleep?: (ms: number) => Promise<void>;
};

let stopCurrent: (() => void) | undefined;
/** Quietens a running alarm without touching the countdown, e.g. so a call can be heard. */
export const silenceCrashAlarm = () => stopCurrent?.();

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** Starts the alarm; the returned function stops it (idempotent). */
export function startCrashAlarm({ voiceCheck, secondsLeft, onOk, native = SahiNative, sleep = wait }: Options): () => void {
  if (!native) return () => {};
  let stopped = false;
  native.startCrashAlarm();
  if (voiceCheck)
    void (async () => {
      await sleep(FIRST_SIREN_MS);
      while (!stopped) {
        native.setSiren(false);
        await native.sayAlarm(t('voice.areYouOk', { s: Math.max(0, secondsLeft()) })).catch(() => {});
        if (stopped) return;
        const heard = await native.listenForOk(LISTEN_MS).catch(() => [] as string[]);
        if (stopped) return;
        if (isOkPhrase(heard)) {
          onOk();
          return;
        }
        native.setSiren(true);
        await sleep(SIREN_MS);
      }
    })();
  const stop = () => {
    if (stopped) return;
    stopped = true;
    native.stopCrashAlarm();
  };
  stopCurrent = stop;
  return stop;
}
