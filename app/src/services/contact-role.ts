/**
 * Emergency-contact mode (FR-CON-1..5): invite code, consent, inbox. The code, texted to this phone's
 * number, proves the number. Requests are held in memory only, their coordinates are dropped after 24 h, and nothing is shown as done before
 * the server answers.
 */
import { create } from 'zustand';

import { getContactIdentity, getContactInstall, setContactIdentity, setContactInstall, type ContactIdentity } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { registerPush } from './push';
import { createContactApi, parseRequest, type ContactRequest } from './relay/contact-role';
import { createCloudSession } from './relay/session';

export const contactApi = createContactApi(createCloudSession({ store: { read: getContactInstall, write: setContactInstall } }));
export type InboxState = 'idle' | 'loading' | 'ready' | 'offline' | 'error' | 'signedOut';
export type InviteProblem = 'wrong' | 'expired' | 'wait' | 'otherNumber' | 'offline';
type State = {
  identity: ContactIdentity | null;
  /** Typed on F1, spent on F3. Memory only. */
  invite: string;
  /** Why the service refused the code, shown where it is typed. */
  problem: InviteProblem | null;
  requests: ContactRequest[];
  inbox: InboxState;
  /** null = not tried yet; false = this phone only gets texts. */
  push: boolean | null;
};

const initial = (): State => ({
  identity: getContactIdentity(), invite: '', problem: null, requests: [], inbox: 'idle', push: null,
});
export const useContact = create<State>(initial);
export const resetContact = () => useContact.setState(initial());

function setIdentity(identity: ContactIdentity | null) {
  setContactIdentity(identity);
  useContact.setState({ identity });
}

export const signedIn = (identity: ContactIdentity | null, now = Date.now()) => !!identity?.token && identity.expiresAt > now;

/** The service refused the token: keep the consent, ask for a new code, forget the requests. */
function expired() {
  const identity = useContact.getState().identity;
  if (identity) setIdentity({ ...identity, token: '' });
  useContact.setState({ requests: [], inbox: 'signedOut' });
}

/** Spaces and dashes are ignored, any case. Null = not a code (10 characters, no 0, 1, I or O). */
export function normalizeCode(raw: string): string | null {
  const code = raw.replace(/[\s\-–—]/g, '').toUpperCase();
  return /^[2-9A-HJ-NP-Z]{10}$/.test(code) ? code : null;
}

const PROBLEMS: Partial<Record<number, InviteProblem>> = { 404: 'wrong', 409: 'otherNumber', 410: 'expired', 429: 'wait' };

async function answer(send: 'accept' | 'decline'): Promise<{ body: unknown } | InviteProblem> {
  const { identity, invite } = useContact.getState();
  const token = identity && signedIn(identity) ? identity.token : '';
  const res = await contactApi[send](invite, token);
  // A dead token must not block a good code: sign with the install instead.
  if (res?.status === 401 && token) {
    expired();
    return answer(send);
  }
  if (res?.status === 200) return { body: res.body };
  return PROBLEMS[res?.status ?? 0] ?? 'offline';
}

/** F3 "Agree": nothing is active, and no consent recorded, until the service links the invitation. */
export async function acceptInvite(): Promise<'accepted' | InviteProblem> {
  const res = await answer('accept');
  if (typeof res === 'string') return res;
  const body = res.body as { token?: unknown; expires_at?: unknown } | null;
  const expiresAt = Date.parse(String(body?.expires_at));
  if (typeof body?.token !== 'string' || Number.isNaN(expiresAt)) return 'offline';
  setIdentity({ token: body.token, expiresAt, consented: true });
  useContact.setState({ invite: '', problem: null });
  void enablePush();
  return 'accepted';
}

export async function declineInvite(): Promise<'declined' | InviteProblem> {
  const res = await answer('decline');
  if (typeof res === 'string') return res;
  useContact.setState({ invite: '', problem: null });
  return 'declined';
}

/** This phone is a contact under another number: drop that registration so this code can be used. */
export async function startOver(): Promise<boolean> {
  if (!(await contactApi.leave())) return false;
  setIdentity(null);
  useContact.setState({ requests: [], inbox: 'signedOut', push: null });
  return true;
}

/** Where a tapped app alert leads; null = this phone is nobody's contact. */
export function pushTarget(): '/contact/inbox' | '/contact/invite' | null {
  const { identity } = useContact.getState();
  if (!identity) return null;
  return signedIn(identity) && identity.consented ? '/contact/inbox' : '/contact/invite';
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
  const res = await contactApi.optOut(useContact.getState().identity?.token ?? '');
  // 401 = the service holds no sign-in for this phone, so there is nothing left to turn off.
  if (res?.status !== 204 && res?.status !== 401) return false;
  setIdentity(null);
  useContact.setState({ requests: [], inbox: 'signedOut', push: null, invite: '', problem: null });
  return true;
}
