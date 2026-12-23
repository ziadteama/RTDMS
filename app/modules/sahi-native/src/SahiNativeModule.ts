import { NativeModule, requireOptionalNativeModule } from 'expo';

import type { SosJson, SosSnapshot, SosStart, NotifyChannel, SahiNativeModuleEvents } from './SahiNative.types';

declare class SahiNativeModule extends NativeModule<SahiNativeModuleEvents> {
  hasTelephony(): boolean;
  /** One test text; the answer comes from Android's sent and delivery callbacks only. */
  sendTestSms?(phone: string, body: string): Promise<'delivered' | 'sent' | 'failed' | 'unknown'>;
  startSos(input: SosJson<SosStart>): SosJson<SosSnapshot[]>;
  cancelSos(uuid: string): SosJson<SosSnapshot[]>;
  sendNow(uuid: string): SosJson<SosSnapshot[]>;
  currentSos(): SosJson<SosSnapshot[]>;
  resumeSos(): SosJson<SosSnapshot[]>;
  clearSos(): boolean;
  allClearSos(uuid: string): SosJson<SosSnapshot[]>;
  retrySos(uuid: string, contactId: string): SosJson<SosSnapshot[]>;
  /** Device Location is switched off: an SOS could not say where you are. */
  locationOff(): boolean;
  openLocationSettings(): void;
  /** Gets a first location early, so an SOS starts with one. */
  warmLocation?(): void;
  /** Shows the current screen over the lock screen (the SOS countdown). */
  setShowOverLock(on: boolean): void;
  mirroredSos(uuid: string): void;
  /** Places the call (CALL_PHONE); `speaker` starts it on speakerphone. */
  call(number: string, speaker: boolean): Promise<void>;
  /** Siren at full alarm volume (sounds in silent mode), torch strobe, shown over the lock screen. */
  startCrashAlarm(): void;
  /** Pauses / resumes only the siren (the voice check needs quiet). */
  setSiren(on: boolean): void;
  /** Stops everything and puts the alarm volume back. */
  stopCrashAlarm(): void;
  /** Speaks on the alarm stream; resolves when done. */
  sayAlarm(text: string): Promise<void>;
  /** Listens (on-device where possible); resolves with what was heard, best first; [] = nothing. */
  listenForOk(timeoutMs: number): Promise<string[]>;
  /** Android 14+: may the app show over the lock screen (full-screen intent)? */
  exactAlarmsAllowed(): boolean;
  canUseFullScreen(): boolean;
  openFullScreenSettings(): void;
  notify(id: number, channel: NotifyChannel, title: string, body: string, url: string | null): void;
  cancel(id: number): void;
  /** Keeps JS timers and the CPU running with the screen off while monitoring. */
  keepAlive(on: boolean): void;
  /** Rewrites the location service notification; false = that service is not running, which is
   * posted as its own notification unless `stoppedTitle` is empty. */
  updateMonitoring(task: string, title: string, body: string, stoppedTitle: string, stoppedBody: string): boolean;
  /** Posts "monitoring stopped" unless pushed back or cancelled within `afterMs`. */
  armStopNotice(afterMs: number, title: string, body: string): void;
  cancelStopNotice(): void;
  /** Android's battery-optimisation exemption. Says nothing about vendor auto-launch. */
  batteryUnrestricted(): boolean;
  startMotion(hz: number): void;
  stopMotion(): void;
  joinWifi(ssid: string, password: string): Promise<boolean>;
  unbindNetwork(): void;
}

/** null outside an Android development build (Expo Go, iOS, web, Jest). */
export default requireOptionalNativeModule<SahiNativeModule>('SahiNative');
