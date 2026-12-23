// FR-ACC-1: anonymous install with its own secret, and the authenticated fetch every
// cloud caller uses (driver SOS here, the contact role elsewhere). Nothing is logged.
import Constants from 'expo-constants';

import { getCloudInstall, setCloudInstall, type CloudInstall } from '@/state/secure';

import { getCloudUrl } from './config';

export type CloudResponse = { status: number; body: unknown };
export type CloudRequest = {
  method: 'GET' | 'POST' | 'PUT' | 'DELETE';
  /** Under /v2, e.g. '/emergencies'. */
  path: string;
  body?: unknown;
  beforeSend?: () => boolean;
  /** A contact identity token from /identity/verify, instead of this install's secret. */
  token?: string;
};

export type SessionDeps = {
  fetch?: typeof fetch;
  baseUrl?: () => string | null;
  store?: { read: () => CloudInstall | null; write: (v: CloudInstall | null) => void };
  timeoutMs?: number;
};

export function createCloudSession({
  fetch: fetchFn = (input, init) => globalThis.fetch(input, init),
  baseUrl = getCloudUrl,
  store = { read: getCloudInstall, write: setCloudInstall },
  timeoutMs = 10_000,
}: SessionDeps = {}) {
  let registering: Promise<CloudInstall | null> | null = null;

  async function send(url: string, { method, path, body, beforeSend }: CloudRequest, headers: Record<string, string>): Promise<CloudResponse | null> {
    if (beforeSend && !beforeSend()) return null;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetchFn(`${url}/v2${path}`, {
        method,
        headers: body === undefined ? headers : { ...headers, 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
      });
      return { status: res.status, body: res.status === 204 ? null : await res.json().catch(() => null) };
    } catch {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  const bearer = (install: CloudInstall) => ({ Authorization: `Bearer ${install.id}.${install.secret}`, 'X-Install-Id': install.id });

  function register(url: string): Promise<CloudInstall | null> {
    registering ??= (async () => {
      const res = await send(url, { method: 'POST', path: '/installs', body: {
        app_version: Constants.expoConfig?.version ?? 'unknown', platform: 'android',
      } }, {});
      const body = res?.status === 201 ? (res.body as { install_id?: unknown; secret?: unknown } | null) : null;
      if (typeof body?.install_id !== 'string' || typeof body.secret !== 'string') return null;
      const install = { id: body.install_id, secret: body.secret, url };
      store.write(install);
      return install;
    })().finally(() => { registering = null; });
    return registering;
  }

  const current = (url: string) => {
    const saved = store.read();
    return saved?.url === url ? saved : null;
  };

  return {
    configured: () => baseUrl() !== null,
    registered: () => { const url = baseUrl(); return url !== null && current(url) !== null; },
    /** Null = not set up, or the service could not be reached. Registers on first use. */
    async request(input: CloudRequest): Promise<CloudResponse | null> {
      const url = baseUrl();
      if (!url) return null;
      if (input.token) return send(url, input, { Authorization: `Bearer ${input.token}` });
      const known = current(url);
      const install = known ?? await register(url);
      if (!install) return null;
      const res = await send(url, input, bearer(install));
      if (res?.status !== 401 || !known) return res;
      // The service no longer knows this install: register again, once.
      store.write(null);
      const fresh = await register(url);
      return fresh ? send(url, input, bearer(fresh)) : res;
    },
    /** Delete all data. The secret is read before the first await, so a wipe may follow at once. */
    async remove(): Promise<boolean> {
      const url = baseUrl();
      const install = url ? current(url) : null;
      if (!url || !install) return false;
      const res = await send(url, { method: 'DELETE', path: '/installs/me' }, bearer(install));
      // 401 = the service no longer knows this install, so there is nothing left to delete.
      if (res?.status !== 204 && res?.status !== 401) return false;
      store.write(null);
      return true;
    },
  };
}

export type CloudSession = ReturnType<typeof createCloudSession>;
export const session = createCloudSession();
