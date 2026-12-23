import { useEffect } from 'react';
import { I18nManager } from 'react-native';

import { seedDemoHistory } from '@/demo/seed';
import { db } from '@/state/db';
import { useSettings } from '@/state/settings';

import { startAlertEngine } from './alerts';
import { startSensitivitySync } from './alerts-sync';
import { startBleLink } from './ble-link';
import { startCalibrationSync } from './calibration-sync';
import { syncContactsIfNeeded } from './contact';
import { startIncidentDelivery } from './incident-delivery';
import { startMonitor } from './monitor';
import { startMonitorStatus } from './monitor-status';
import { startPauseSync } from './pause-sync';
import { startPoller } from './poller';
import { startTripManager } from './trips';

/**
 * Starts the background services once the driver has consented and finished onboarding, and
 * stops them while monitoring is paused, except the link that tells the unit so. Restarts them when the Pi source changes.
 */
export function useRuntime(): void {
  const onboarded = useSettings((s) => s.onboarded);
  const paused = useSettings((s) => s.paused);
  const demo = useSettings((s) => s.demo);
  const baseUrl = useSettings((s) => s.baseUrl);

  useEffect(() => {
    // English only: clear any RTL preference an earlier build persisted natively.
    if (I18nManager.isRTL) {
      I18nManager.allowRTL(false);
      I18nManager.forceRTL(false);
    }
  }, []);

  useEffect(() => {
    if (demo) seedDemoHistory();
    else db.deleteDemo();
  }, [demo]);

  useEffect(() => {
    if (onboarded && !demo) return startIncidentDelivery();
  }, [onboarded, demo]);

  useEffect(() => {
    return startCalibrationSync();
  }, []);

  useEffect(() => {
    void syncContactsIfNeeded();
  }, []);

  // Not gated on onboarding: pairing happens during it and the pair screen waits for the link.
  // The service watches the pairing in the stores itself (and sits idle with no timers if none).
  // It stays up during a pause: the unit resumes its own alerts once this phone is gone.
  useEffect(() => {
    const stops = [startBleLink(), startPauseSync()];
    return () => stops.forEach((stop) => stop());
  }, []);

  useEffect(() => {
    if (!onboarded || paused) return;
    // Monitor status first: it looks for a gap before the trip manager closes the old trip, and
    // on stop still knows which trip was running.
    const stops = [startMonitorStatus(), startPoller(), startTripManager(), startAlertEngine(), startMonitor(), startSensitivitySync()];
    return () => stops.forEach((stop) => stop());
  }, [onboarded, paused, demo, baseUrl]);
}
