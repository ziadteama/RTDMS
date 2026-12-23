/** The contact role of the v2 API (`relay/src/http/router.ts`). Null = not set up or unreachable. */
import type { CloudSession } from './session';
import type { AckKind } from './types';

export type ContactRequest = {
  id: string;
  kind: 'crash' | 'manual' | 'unresponsive';
  status: 'active' | 'resolved' | 'retracted';
  driverName: string;
  /** Only when the driver chose to share it. */
  driverPhone: string | null;
  createdAt: number;
  locationExpiresAt: number;
  location: { lat: number; lon: number; at: number | null } | null;
  /** "I'm on it", as the server holds it. */
  onIt: boolean;
};

export const DAY_MS = 86_400_000;

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export function parseRequest(v: unknown): ContactRequest | null {
  if (!isObj(v) || typeof v.client_id !== 'string') return null;
  const { kind, status } = v;
  const createdAt = Date.parse(String(v.created_at));
  if ((kind !== 'crash' && kind !== 'manual' && kind !== 'unresponsive') || Number.isNaN(createdAt)) return null;
  if (status !== 'active' && status !== 'resolved' && status !== 'retracted') return null;
  const expires = Date.parse(String(v.coordinates_expire_at));
  const loc = isObj(v.location) ? v.location : null;
  const lat = num(loc?.lat);
  const lon = num(loc?.lon);
  const acks = (Array.isArray(v.contacts) ? v.contacts : []).flatMap((c) =>
    isObj(c) && Array.isArray(c.acknowledgements) ? c.acknowledgements : []);
  return {
    id: v.client_id,
    kind,
    status,
    driverName: typeof v.driver_name === 'string' ? v.driver_name : '',
    driverPhone: typeof v.driver_phone === 'string' && /^\+\d{7,15}$/.test(v.driver_phone) ? v.driver_phone : null,
    createdAt,
    // Never later than 24 h, whatever the service says.
    locationExpiresAt: Math.min(Number.isNaN(expires) ? Infinity : expires, createdAt + DAY_MS),
    location: lat !== null && lon !== null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon, at: num(loc?.fix_at) } : null,
    onIt: acks.some((a) => isObj(a) && a.kind === 'on_my_way'),
  };
}

export function createContactApi(cloud: CloudSession) {
  const at = (id: string) => `/emergencies/${encodeURIComponent(id)}`;
  return {
    configured: cloud.configured,
    /** An empty token signs with this phone's contact install (registered on first use). */
    accept: (invite: string, token: string) =>
      cloud.request({ method: 'POST', path: `/contacts/invites/${encodeURIComponent(invite)}/accept`, token }),
    decline: (invite: string, token: string) =>
      cloud.request({ method: 'POST', path: `/contacts/invites/${encodeURIComponent(invite)}/decline`, token }),
    /** Ends app alerts from every driver linked to this phone. */
    optOut: (token: string) => cloud.request({ method: 'POST', path: '/contacts/opt-out', body: {}, token }),
    inbox: (token: string) => cloud.request({ method: 'GET', path: '/inbox', token }),
    get: (token: string, id: string) => cloud.request({ method: 'GET', path: at(id), token }),
    acknowledge: (token: string, id: string, kind: AckKind) =>
      cloud.request({ method: 'POST', path: `${at(id)}/acknowledgements`, body: { kind }, token }),
    deviceToken: (token: string, fcm: string) =>
      cloud.request({ method: 'PUT', path: '/device-tokens', body: { platform: 'android', fcm_token: fcm }, token }),
    /** Deletes this phone's contact install, to start over with a different number. */
    leave: cloud.remove,
  };
}

export type ContactApi = ReturnType<typeof createContactApi>;
