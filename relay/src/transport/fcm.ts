import { createPrivateKey, sign, type KeyObject } from "node:crypto";
import { readFileSync } from "node:fs";
import { ChannelError, type PushSender, type pushPayload } from "./channels.ts";

const scope = "https://www.googleapis.com/auth/firebase.messaging";
const google = { oauth: "https://oauth2.googleapis.com/token", fcm: "https://fcm.googleapis.com" };
const encode = (data: object) => Buffer.from(JSON.stringify(data)).toString("base64url");

function retryable(status: number) {
  return status === 408 || status === 429 || status >= 500;
}

export class FcmSender implements PushSender {
  private readonly email: string;
  private readonly project: string;
  private readonly key: KeyObject;
  private readonly endpoints: typeof google;
  private readonly clock: () => number;
  private cached?: { token: string; expires: number };
  private refreshing?: Promise<string>;

  constructor(raw: string, endpoints = google, clock = Date.now) {
    this.endpoints = endpoints;
    this.clock = clock;
    const account = JSON.parse(raw) as Record<string, unknown>;
    if (account.type !== "service_account" || typeof account.client_email !== "string" || !account.client_email
      || typeof account.project_id !== "string" || !/^[\w-]+$/.test(account.project_id)
      || typeof account.private_key !== "string") throw Error("Invalid FCM service account");
    this.key = createPrivateKey(account.private_key);
    if (this.key.asymmetricKeyType !== "rsa") throw Error("Invalid FCM private key");
    this.email = account.client_email;
    this.project = account.project_id;
  }

  private async refresh() {
    const now = this.clock();
    const iat = Math.floor(now / 1000);
    const unsigned = encode({ alg: "RS256", typ: "JWT" }) + "." +
      encode({ iss: this.email, scope, aud: this.endpoints.oauth, iat, exp: iat + 3600 });
    const assertion = unsigned + "." + sign("RSA-SHA256", Buffer.from(unsigned), this.key).toString("base64url");
    const response = await fetch(this.endpoints.oauth, {
      method: "POST", redirect: "error", signal: AbortSignal.timeout(5000),
      body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion }),
    });
    if (!response.ok) throw new ChannelError(retryable(response.status) ? "retry" : "failed");
    const { access_token, expires_in } = await response.json() as Record<string, unknown>;
    if (typeof access_token !== "string" || !access_token ||
      typeof expires_in !== "number" || !Number.isFinite(expires_in) || expires_in <= 0) throw new ChannelError("failed");
    this.cached = { token: access_token, expires: now + expires_in * 1000 };
    return access_token;
  }

  private async token() {
    if (this.cached && this.cached.expires > this.clock()) return this.cached.token;
    this.refreshing ??= this.refresh().finally(() => { this.refreshing = undefined; });
    return this.refreshing;
  }

  async send(_key: string, token: string, payload: ReturnType<typeof pushPayload>, stillAllowed?: () => Promise<boolean>) {
    const bearer = await this.token();
    if (stillAllowed && !await stillAllowed()) throw new ChannelError("suppressed");
    const response = await fetch(`${this.endpoints.fcm}/v1/projects/${this.project}/messages:send`, {
      method: "POST", redirect: "error", signal: AbortSignal.timeout(5000),
      headers: { Authorization: "Bearer " + bearer, "Content-Type": "application/json" },
      body: JSON.stringify({ message: {
        token, data: { client_id: payload.client_id }, notification: { title: payload.title },
        android: { priority: "HIGH", ttl: "120s", notification: { channel_id: "sahi-emergency", tag: payload.client_id } },
      } }),
    });
    if (response.ok) return;
    if (response.status === 401) {
      if (this.cached?.token === bearer) this.cached = undefined;
      throw new ChannelError("retry");
    }
    if (retryable(response.status)) throw new ChannelError("retry");
    if (response.status === 404) {
      const body = await response.json().catch(() => undefined) as
        { error?: { details?: { errorCode?: string }[] } } | undefined;
      if (Array.isArray(body?.error?.details) &&
        body.error.details.some(d => d?.errorCode === "UNREGISTERED")) throw new ChannelError("unregistered");
    }
    throw new ChannelError("failed");
  }
}

export function configuredFcm(env = process.env) {
  try {
    const raw = env.FCM_SERVICE_ACCOUNT_JSON ??
      (env.GOOGLE_APPLICATION_CREDENTIALS ? readFileSync(env.GOOGLE_APPLICATION_CREDENTIALS, "utf8") : undefined);
    if (raw) return new FcmSender(raw);
  } catch {
    // Credential contents and file paths never reach logs.
  }
  return undefined;
}
