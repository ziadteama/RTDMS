/** The A5 flow as state: which screen, and what each tap does. Logic lives in src/pi/pairing.ts. */
import { useCallback, useEffect, useRef, useState } from 'react';

import { getBleLink } from '@/pi/ble';
import { requestBlePermissions } from '@/pi/ble/permissions';
import type { BleUnit } from '@/pi/ble/types';
import { lookForUnit, pairUnit, type ClaimResult } from '@/pi/pairing';
import type { UnitLabel } from '@/pi/pairing-code';
import { holdBleLink } from '@/services/ble-link';
import { useSettings } from '@/state/settings';

/** The unit's pairing window, and how long we look for it. */
export const WINDOW_S = 60;

export type PairScreen =
  | 'button' | 'searching' | 'scan' | 'code' | 'claiming' | 'paired'
  | 'not-found' | 'wrong-code' | 'expired' | 'bluetooth-off' | 'bluetooth-blocked' | 'owned' | 'update'
  | 'locked' | 'failed' | 'reset';

const AFTER: Record<Exclude<ClaimResult, 'paired'>, PairScreen> = {
  window_closed: 'expired',
  wrong_code: 'wrong-code',
  owned: 'owned',
  rate_limited: 'locked',
  bad_request: 'failed',
  update: 'update',
  connection: 'failed',
};
const OPEN: PairScreen[] = ['searching', 'scan', 'code'];

export function usePairing(alreadyPaired: boolean, pause = 1000) {
  const [screen, setScreen] = useState<PairScreen>(alreadyPaired ? 'paired' : 'button');
  const [unit, setUnit] = useState<BleUnit | null>(null);
  const [deadline, setDeadline] = useState(0);
  const run = useRef(0);
  const release = useRef<(() => void) | null>(null);
  const busy = useRef(false);

  const stop = useCallback(() => { run.current += 1; }, []);
  const letGo = useCallback(() => { release.current?.(); release.current = null; }, []);
  useEffect(() => () => { stop(); letGo(); }, [stop, letGo]);

  const go = useCallback((next: PairScreen) => {
    if (!OPEN.includes(next) && next !== 'claiming') stop();
    setScreen(next);
  }, [stop]);

  /** "I pressed the button": look until the unit's window is open or the minute is over. */
  const search = useCallback(async () => {
    const attempt = ++run.current;
    const current = () => attempt === run.current;
    const link = getBleLink();
    if (!(await requestBlePermissions())) return go('bluetooth-blocked');
    release.current ??= holdBleLink();
    const until = Date.now() + WINDOW_S * 1000;
    setUnit(null);
    setDeadline(until);
    setScreen('searching');
    let seen: 'waiting' | 'owned' | 'update' | 'none' = 'none';
    try {
      if (!(await link.radioOn())) return go('bluetooth-off');
      while (current() && Date.now() < until) {
        const found = await lookForUnit(link);
        if (!current()) return;
        if (found.kind === 'ready') {
          setUnit(found.unit);
          setDeadline(Date.now() + found.secondsLeft * 1000);
          return;
        }
        if (found.kind === 'mine') {
          useSettings.getState().set({ bleName: found.unit.name, bleDeviceId: found.unit.id, demo: false });
          letGo();
          return go('paired');
        }
        // An older or already owned unit will not change by waiting.
        if (found.kind === 'owned' || found.kind === 'update') return go(found.kind);
        if (found.kind === 'waiting') seen = 'waiting';
        await new Promise((r) => setTimeout(r, pause));
      }
    } catch {
      if (current()) go('not-found');
      return;
    }
    if (current()) go(seen === 'waiting' ? 'expired' : 'not-found');
  }, [go, letGo, pause]);

  // The countdown is the unit's window: when it is over, no code can be accepted.
  useEffect(() => {
    if (!unit || !OPEN.includes(screen)) return;
    const timer = setTimeout(() => go('expired'), Math.max(0, deadline - Date.now()));
    return () => clearTimeout(timer);
  }, [unit, screen, deadline, go]);

  const claim = useCallback(async (label: UnitLabel) => {
    if (busy.current || !unit) return;
    busy.current = true;
    const attempt = run.current;
    setScreen('claiming');
    try {
      // A confirmed claim is stored even if the driver has left: the unit is ours now.
      const result = await pairUnit(getBleLink(), unit, label);
      if (result === 'paired') {
        letGo();
        go('paired');
      } else if (attempt === run.current) {
        go(AFTER[result]);
      }
    } catch {
      if (attempt === run.current) go('failed');
    } finally {
      busy.current = false;
    }
  }, [unit, go, letGo]);

  return { screen, unit, deadline, search, claim, go };
}
