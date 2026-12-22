export type MotionEvent = {
  /** Flattened [t_ms, ax, ay, az, gx, gy, gz] * n. Accel in m/s² (gravity included), gyro in rad/s. */
  samples: number[];
};

export type SosContact = {
  id: string;
  name: string;
  phone: string;
  state: 'QUEUED' | 'SUBMITTING' | 'SENT' | 'DELIVERED' | 'FAILED' | 'UNKNOWN';
  confirmed?: boolean;
};
export type SosStart = {
  id: number;
  uuid: string;
  kind: 'manual' | 'crash' | 'unresponsive';
  seconds: number;
  contacts: Pick<SosContact, 'id' | 'name' | 'phone'>[];
  fix: { lat: number; lon: number; at: number; accuracy?: number | null } | null;
};
export type SosSnapshot = Pick<SosStart, 'id' | 'uuid' | 'kind'> & {
  stage: 'COUNTDOWN' | 'DISPATCHING' | 'DISPATCHED' | 'CANCELLED';
  trigger: number;
  deadline: number;
  remaining: number;
  contacts: SosContact[];
  decision?: boolean;
  mirrored?: boolean;
  archivedSent?: number;
  archivedUnknown?: boolean;
  limited?: boolean;
  demo?: boolean;
};
export type SosJson<T> = string & { readonly __sos: T };

export type SahiNativeModuleEvents = {
  onMotion: (e: MotionEvent) => void;
  onSosChange: () => void;
};

export type NotifyChannel = 'alerts' | 'alerts_sound' | 'alerts_vib' | 'alerts_quiet' | 'alerts_max' | 'sos';

export type FaceSample = {
  faceFound: boolean;
  ear: number | null;
  earLeft: number | null;
  earRight: number | null;
  earValid: boolean;
  yaw: number | null;
  pitch: number | null;
  faceBoxFraction: number;
  luma: number;
  t: number;
};
