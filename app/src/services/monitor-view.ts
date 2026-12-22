/**
 * The one order in which Drive and the monitoring notification decide what matters:
 * active SOS, then the strongest alert, then lost protection, then normal. Pure.
 */
import type { DriverState } from '@/pi/alert';
import type { AlertPattern } from '@/pi/types';
import type { Connection } from '@/state/live';

export type DriveInputs = {
  sos: boolean;
  paused: boolean;
  serviceRefused: boolean;
  connection: Connection;
  btOff: boolean;
  state: DriverState;
  pattern: AlertPattern | null;
  calibrationNeeded: boolean;
  /** Crash detection is wanted but there is no fresh fix. */
  noGps: boolean;
  /** Sahi stopped in the background during the last drive. */
  gap: boolean;
};

export type DriveView =
  | 'sos' | 'alert'
  | 'paused' | 'refused' | 'connecting' | 'btOff' | 'offline' | 'noFace' | 'noGps' | 'calibrate' | 'gap'
  | 'starting' | 'ready';

export function driveView(i: DriveInputs): DriveView {
  if (i.sos) return 'sos';
  if (i.connection === 'online' && i.pattern !== null && i.pattern !== 'none') return 'alert';
  if (i.paused) return 'paused';
  if (i.serviceRefused) return 'refused';
  if (i.connection !== 'online') return i.btOff ? 'btOff' : i.connection === 'connecting' ? 'connecting' : 'offline';
  if (i.state === 'noFace') return 'noFace';
  if (i.noGps) return 'noGps';
  if (i.calibrationNeeded) return 'calibrate';
  if (i.gap) return 'gap';
  return i.state === 'starting' ? 'starting' : 'ready';
}
