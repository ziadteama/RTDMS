import type { IncomingMessage, ServerResponse } from "node:http";
import { randomBytes, randomUUID } from "node:crypto";
import { DAY, type Install, type Store, type Emergency } from "../store/Store.ts";
import type { SmsProvider } from "../transport/channels.ts";
import type { RateLimiter } from "../domain/limiter.ts";
import { emergency, isValidUuid } from "../domain/validate.ts";
import { applyFacts, buildEmergency, present, stop } from "../service/emergencies.ts";
import { answerInvite, contactDriver, otp, reinvite, replace, revoke, verified, verify } from "../service/contacts.ts";
import { retention } from "../service/retention.ts";
import { parseJsonBody } from "./bodyParser.ts";
import { authenticate, digest, matches } from "./auth.ts";
import { fail, Problem } from "./problem.ts";

export interface RouterDependencies {
  store: Store;
  sms: SmsProvider;
  limiter: RateLimiter;
  opsToken?: string;
  clock?: () => number;
}

function sendJson(res: ServerResponse, status: number, body?: unknown) {
  res.writeHead(status, {
    "content-type": status >= 400 ? "application/problem+json" : "application/json",
    "cache-control": "no-store"
  });
  res.end(JSON.stringify(body));
}

async function body(req: IncomingMessage): Promise<Record<string, unknown>> {
  const parsed = await parseJsonBody(req);
  if (!parsed.ok) fail(400, parsed.error);
  if (!parsed.data || typeof parsed.data !== "object" || Array.isArray(parsed.data)) fail(400, "invalid_body");
  return parsed.data as Record<string, unknown>;
}

function limit(d: RouterDependencies, key: string, count = 60, window = 60000) {
  const result = d.limiter.check(key, count, window);
  if (!result.allowed) throw new Problem(429, "rate_limited", result.retryAfterSec);
}

async function register(req: IncomingMessage, d: RouterDependencies) {
  const b = await body(req);
  if (typeof b.app_version !== "string" || (b.platform !== undefined && b.platform !== "android")
    || (b.attestation !== undefined && typeof b.attestation !== "string")) fail(400, "invalid_install");
  const secret = randomBytes(32).toString("base64url");
  const install_id = randomUUID();
  await d.store.register({ id: install_id, hash: digest(secret), driver: "", contacts: [] });
  return { install_id, secret };
}

function contactAllowed(route: string) {
  return route === "GET /v2/inbox" || route === "PUT /v2/device-tokens"
    || route === "POST /v2/contacts/opt-out" || route.startsWith("POST /v2/contacts/invites/") || route.startsWith("GET /v2/emergencies/")
    || route.endsWith("/acknowledgements");
}

async function dispatch(req: IncomingMessage, res: ServerResponse, d: RouterDependencies) {
  const { store, clock = Date.now } = d;
  const path = req.url?.split("?")[0] ?? "";
  const route = req.method + " " + path;
  const header = req.headers.authorization;
  const ip = req.socket.remoteAddress;
  if (route === "GET /v2/health") return sendJson(res, 200, { status: "ok", version: "2", sms_provider: "ok", push: "ok" });
  if (route === "GET /v2/ready") {
    try { await store.ready(); } catch { fail(503, "unavailable"); }
    return sendJson(res, 200, { status: "ok" });
  }
  if (route === "POST /v2/internal/retention") {
    if (!d.opsToken || !matches(header ?? "", digest("Bearer " + d.opsToken))) fail(401, "unauthorized");
    await retention(store, clock);
    return sendJson(res, 204);
  }
  if (route === "POST /v2/installs") {
    limit(d, "signup:" + ip, 10);
    return sendJson(res, 201, await register(req, d));
  }
  limit(d, "ip:" + ip, 120);
  const auth = await authenticate(store, header, clock());
  if (!auth) fail(401, "unauthorized");
  const i = auth.install;
  if (auth.contactOnly && !contactAllowed(route)) fail(401, "unauthorized");
  limit(d, i.id);
  if (route === "DELETE /v2/installs/me") {
    await store.remove(i.id);
    return sendJson(res, 204);
  }
  if (route === "PUT /v2/contacts") {
    limit(d, "contacts:" + i.id, 10);
    limit(d, "contacts-ip:" + ip, 30);
    return sendJson(res, 200, await replace(store, i.id, await body(req), clock()));
  }
  const action = /^POST \/v2\/contacts\/([^/]+)\/(revoke|invite)$/.exec(route);
  if (action) return sendJson(res, 200, await driverAction(d, i.id, ip, action[1]!, action[2]!));
  if (route === "PUT /v2/device-tokens") {
    const { platform, fcm_token } = await body(req);
    if (platform !== "android" || typeof fcm_token !== "string" || !fcm_token) fail(400, "invalid_token");
    await store.update(i.id, install => { install.token = fcm_token; });
    return sendJson(res, 204);
  }
  if (route.startsWith("POST /v2/identity/") || path.startsWith("/v2/contacts/invites/") || route === "GET /v2/inbox" || route === "POST /v2/contacts/opt-out")
    return contactRoutes(req, res, d, i, route, auth.contactOnly ? header!.slice("Bearer ".length) : undefined);
  return emergencyRoutes(req, res, d, i, route, auth.contactOnly);
}

async function driverAction(d: RouterDependencies, id: string, ip: string | undefined, contact: string, action: string) {
  const { store, clock = Date.now } = d;
  if (!isValidUuid(contact)) fail(404, "not_found");
  if (action === "revoke") return revoke(store, id, contact.toLowerCase(), clock());
  limit(d, "invite:" + id, 10, 3600000);
  limit(d, "invite-ip:" + ip, 20, 3600000);
  return reinvite(store, id, contact.toLowerCase(), clock());
}

async function contactRoutes(req: IncomingMessage, res: ServerResponse, d: RouterDependencies, i: Install, route: string, held?: string) {
  const { store, sms, clock = Date.now } = d;
  if (route === "POST /v2/identity/otp") {
    limit(d, "otp:" + i.id, 3);
    await otp(store, sms, i.id, (await body(req)).phone, clock());
    return sendJson(res, 202);
  }
  if (route === "POST /v2/identity/verify") {
    const { phone, code } = await body(req);
    return sendJson(res, 200, await verify(store, i.id, phone, code, clock()));
  }
  const invite = /^POST \/v2\/contacts\/invites\/([^/]+)\/(accept|decline)$/.exec(route);
  if (invite) {
    const retry = await store.inviteAttempt(i.id, digest(req.socket.remoteAddress ?? "unknown"), clock());
    if (retry) throw new Problem(429, "rate_limited", retry);
    return sendJson(res, 200, await answerInvite(store, i.id, invite[1]!, invite[2] === "decline", clock(), held));
  }
  if (route === "POST /v2/contacts/opt-out") {
    if (!verified(i, clock())) fail(401, "unauthorized");
    const { driver_id } = await body(req);
    if (driver_id !== undefined && !isValidUuid(driver_id)) fail(400, "invalid_driver_id");
    const found = await store.optOut(i.id, driver_id?.toLowerCase());
    if (!found && driver_id) fail(404, "not_found");
    return sendJson(res, 204);
  }
  if (route !== "GET /v2/inbox") fail(404, "not_found");
  if (!verified(i, clock())) fail(401, "unauthorized");
  const emergencies = [];
  for (const e of await store.inbox(i.id, clock() - DAY)) {
    if (e.status !== "active") continue;
    const driver = await contactDriver(store, i, e, clock());
    if (driver) emergencies.push(present(e, i.id, clock(), driver));
  }
  sendJson(res, 200, { emergencies });
}

async function emergencyRoutes(req: IncomingMessage, res: ServerResponse, d: RouterDependencies, i: Install, route: string, contactOnly: boolean) {
  const { store, clock = Date.now } = d;
  if (route === "POST /v2/emergencies") {
    const input = emergency(await body(req));
    if (!input) fail(400, "invalid_emergency");
    await retention(store, clock);
    const { event, fresh } = await store.create(i.id, input.client_id, driver => {
      const result = buildEmergency(driver, input, clock());
      limit(d, "events:" + i.id, 5, 3600000);
      limit(d, "events-ip:" + req.socket.remoteAddress, 30, 3600000);
      return result;
    });
    if (event.owner !== i.id) fail(404, "not_found");
    return sendJson(res, fresh ? 201 : 200, present(event, i.id, clock()));
  }
  const match = /^(GET|POST) \/v2\/emergencies\/([^/]+)(?:\/(cancel|retract|facts|acknowledgements))?$/.exec(route);
  const id = match?.[2]?.toLowerCase();
  const action = match?.[3];
  if (!isValidUuid(id) || !!action !== (req.method === "POST")) fail(404, "not_found");
  const e = await store.get(id);
  if (!e || e.created + 30 * DAY <= clock() || (contactOnly && e.owner === i.id)) fail(404, "not_found");
  const driver = e.owner === i.id ? undefined : await contactDriver(store, i, e, clock());
  if (e.owner !== i.id && !driver) fail(404, "not_found");
  if (!action) return sendJson(res, 200, present(e, i.id, clock(), driver));
  if (action === "acknowledgements") {
    if (!verified(i, clock())) fail(401, "unauthorized");
    const { kind } = await body(req);
    if (kind !== "seen" && kind !== "on_my_way" && kind !== "called_driver") fail(400, "invalid_kind");
    const at = new Date(clock()).toISOString();
    const saved = await store.edit(id, event => acknowledge(event, i, kind, at));
    if (!saved) fail(404, "not_found");
    return sendJson(res, 201, { kind, at });
  }
  if (i.id !== e.owner) fail(404, "not_found");
  const data = action === "facts" || Number(req.headers["content-length"]) || req.headers["transfer-encoding"]
    ? await body(req) : {};
  if (action !== "facts") {
    const { reason } = data;
    if (reason !== undefined && reason !== "driver_ok" && reason !== "false_alarm" && reason !== "test")
      fail(400, "invalid_reason");
  }
  const result = await store.edit(id, event => {
    const now = clock();
    if (event.created + 30 * DAY <= now) fail(404, "not_found");
    if (action !== "cancel") applyFacts(event, data, now);
    return action === "facts" ? {} : stop(event, action === "retract", now);
  });
  if (!result) fail(404, "not_found");
  sendJson(res, 200, present(result, i.id, clock()));
}

function acknowledge(e: Emergency, i: Install, kind: "seen" | "on_my_way" | "called_driver", at: string) {
  const recipient = e.recipients.find(r => r.member === i.id);
  if (!recipient) fail(404, "not_found");
  recipient.acknowledgements.push({ kind, at });
  return {};
}

export async function routeRequest(req: IncomingMessage, res: ServerResponse, d: RouterDependencies) {
  try {
    await dispatch(req, res, d);
  } catch (error) {
    if (!(error instanceof Problem)) throw error;
    const { type, status, retry } = error;
    if (retry) res.setHeader("Retry-After", retry);
    sendJson(res, status, { type, title: type.replaceAll("_", " "), status });
  }
}
