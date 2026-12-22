/**
 * Emergency-contact mode (FR-CON-1..5): invitation, phone verification, consent, inbox. Requests are
 * held in memory only, their coordinates are dropped after 24 h, and nothing is shown as done before
 * the server answers.
 */
import { create } from 'zustand';

import { getContactIdentity, getContactInstall, setContactIdentity, setContactInstall, type ContactIdentity } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { registerPush } from './push';
import { createContactApi, parseRequest, type ContactRequest } from './relay/contact-role';
import { createCloudSession } from './relay/session';

export const contactApi = createContactApi(createCloudSession({ store: { read: getContactInstall, write: setContactInstall } }));
/** How long before another code can be asked for (the service allows 3 a minute). */
export const RESEND_MS = 30_000;

export type InboxState = 'idle' | 'loading' | 'ready' | 'offline' | 'error' | 'signedOut';
type State = {
  identity: ContactIdentity | null;
  /** Typed on F1, spent on F3. */
  invite: string;
  phone: string;
  codeSentAt: number | null;
  requests: ContactRequest[];
  inbox: InboxState;
  /** null = not tried yet; false = this phone only gets texts. */
  push: boolean | null;
};

const initial = (): State => ({
  identity: getContactIdentity(), invite: '', phone: '', codeSentAt: null, requests: [], inbox: 'idle', push: null,
});
export const useContact = create<State>(initial);
export const resetContact = () => useContact.setState(initial());

function setIdentity(identity: ContactIdentity | null) {
  setContactIdentity(identity);
  useContact.setState({ identity });
}

export const signedIn = (identity: ContactIdentity | null, now = Date.now()) => !!identity?.token && identity.expiresAt > now;

/** The service refused the token: keep the consent, ask to verify again, forget the requests. */
function expired() {
  const identity = useContact.getState().identity;
  if (identity) setIdentity({ ...identity, token: '' });
  useContact.setState({ requests: [], inbox: 'signedOut' });
}

export type CodeResult = 'sent' | 'wait' | 'bad' | 'offline';
export async function sendCode(phone: string, now = Date.now()): Promise<CodeResult> {
  const { codeSentAt, phone: last } = useContact.getState();
  if (codeSentAt && phone === last && now - codeSentAt < RESEND_MS) return 'wait';
  const res = await contactApi.sendCode(phone);
  if (!res) return 'offline';
  if (res.status === 429) return 'wait';
  if (res.status !== 202) return 'bad';
  useContact.setState({ phone, codeSentAt: now });
  return 'sent';
}

export type VerifyResult = 'verified' | 'wrong' | 'wait' | 'offline';
export async function verifyCode(code: string): Promise<VerifyResult> {
  const { phone, identity } = useContact.getState();
  const res = await contactApi.verify(phone, code);
  if (!res) return 'offline';
  if (res.status === 429) return 'wait';
  const body = res.body as { token?: unknown; expires_at?: unknown } | null;
  const expiresAt = Date.parse(String(body?.expires_at));
  if (res.status !== 200 || typeof body?.token !== 'string' || Number.isNaN(expiresAt)) return 'wrong';
  setIdentity({ phone, token: body.token, expiresAt, consented: identity?.phone === phone && identity.consented });
  return 'verified';
}

export type AcceptResult = 'accepted' | 'mismatch' | 'expired' | 'signedOut' | 'offline';
/** F3 "Agree": the consent is recorded only once the service has linked the invitation. */
export async function acceptInvite(): Promise<AcceptResult> {
  const { identity, invite } = useContact.getState();
  if (!identity || !signedIn(identity)) return 'signedOut';
  const res = await contactApi.accept(identity.token, invite);
  if (!res) return 'offline';
  if (res.status === 401) { expired(); return 'signedOut'; }
  if (res.status === 410) return 'expired';
  if (res.status !== 200) return 'mismatch';
  setIdentity({ ...identity, consented: true });
  useContact.setState({ invite: '' });
  void enablePush();
  return 'accepted';
}

/** A driver who also helps someone keeps both roles; anyone else becomes contact-only. */
export function enterContactRole(): void {
  const { onboarded, role, set } = useSettings.getState();
  set(onboarded && role !== 'contact' ? { role: 'both' } : { role: 'contact', onboarded: true });
}

export async function enablePush(): Promise<void> {
  const { identity } = useContact.getState();
  if (!identity?.consented || !signedIn(identity)) return;
  const push = await registerPush(async (fcm) => (await contactApi.deviceToken(identity.token, fcm))?.status === 204);
  useContact.setState({ push });
}

/** Removes what may no longer be kept: coordinates after 24 h, requests after 30 days. */
export function purgeExpired(now = Date.now()): void {
  const { requests } = useContact.getState();
  if (!requests.some((r) => (r.location && r.locationExpiresAt <= now) || r.createdAt + 30 * 86_400_000 <= now)) return;
  useContact.setState({ requests: requests
    .filter((r) => r.createdAt + 30 * 86_400_000 > now)
    .map((r) => (r.locationExpiresAt <= now ? { ...r, location: null } : r)) });
}

function store(requests: ContactRequest[], inbox: InboxState) {
  useContact.setState({ requests: [...requests].sort((a, b) => b.createdAt - a.createdAt), inbox });
  purgeExpired();
}

export async function refreshInbox(): Promise<void> {
  const { identity, requests: cached } = useContact.getState();
  if (!identity || !signedIn(identity)) return expired();
  purgeExpired();
  if (!cached.length) useContact.setState({ inbox: 'loading' });
  const res = await contactApi.inbox(identity.token);
  if (!res) return useContact.setState({ inbox: cached.length ? 'offline' : 'error' });
  if (res.status === 401) return expired();
  const list = (res.body as { emergencies?: unknown } | null)?.emergencies;
  if (res.status !== 200 || !Array.isArray(list)) return useContact.setState({ inbox: 'error' });
  const active = list.flatMap((e) => parseRequest(e) ?? []);
  // The inbox only lists active requests. Ask what became of the ones that left it.
  const gone = await Promise.all(cached.filter((c) => !active.some((a) => a.id === c.id)).map(async (old) => {
    const one = await contactApi.get(identity.token, old.id);
    if (!one) return old;
    return one.status === 200 ? parseRequest(one.body) : null;
  }));
  store([...active, ...gone.flatMap((g) => g ?? [])], 'ready');
}

export async function refreshRequest(id: string): Promise<void> {
  const { identity, requests } = useContact.getState();
  if (!identity || !signedIn(identity)) return expired();
  purgeExpired();
  const res = await contactApi.get(identity.token, id);
  if (!res) return useContact.setState({ inbox: requests.some((r) => r.id === id) ? 'offline' : 'error' });
  if (res.status === 401) return expired();
  const one = res.status === 200 ? parseRequest(res.body) : null;
  const rest = useContact.getState().requests.filter((r) => r.id !== id);
  if (one) store([...rest, one], 'ready');
  else if (res.status === 404) store(rest, 'ready');
  else useContact.setState({ inbox: 'error' });
}

export async function acknowledge(id: string): Promise<boolean> {
  const { identity } = useContact.getState();
  if (!identity || !signedIn(identity)) return false;
  const res = await contactApi.acknowledge(identity.token, id, 'on_my_way');
  if (res?.status !== 201) return false;
  useContact.setState({ requests: useContact.getState().requests.map((r) => (r.id === id ? { ...r, onIt: true } : r)) });
  return true;
}

/** F7 opt out. False = the service did not confirm, so app alerts are still on. */
export async function optOut(): Promise<boolean> {
  if (!(await contactApi.leave())) return false;
  setIdentity(null);
  useContact.setState({ requests: [], inbox: 'signedOut', push: null, invite: '' });
  return true;
}
