import { randomUUID } from "node:crypto";
import { IncomingMessage } from "node:http";
import { Socket } from "node:net";
import { afterEach, beforeEach, expect } from "vitest";
import { Pool } from "pg";
import { createRelayServer } from "../src/http/server.ts";
import { SlidingWindowLimiter } from "../src/domain/limiter.ts";
import { MemoryStore } from "../src/store/MemoryStore.ts";
import { PgStore } from "../src/store/PgStore.ts";
import { migrate } from "../src/store/migrate.ts";
import { type Store } from "../src/store/Store.ts";
import { FakeSmsProvider, FakePushSender } from "../src/transport/channels.ts";
import { OutboxWorker } from "../src/service/outboxWorker.ts";

export const database = process.env.TEST_DATABASE_URL;

/** Call inside a describe block: a fresh store per test, in its own schema for Postgres. */
export function useStore(backend: string) {
  const ref = {} as { store: Store };
  let admin: Pool | undefined;
  let pool: Pool | undefined;
  let schema: string | undefined;

  beforeEach(async () => {
    if (backend === "memory") {
      ref.store = new MemoryStore();
    } else if (database) {
      schema = "relay_test_" + randomUUID().replaceAll("-", "");
      admin = new Pool({ connectionString: database });
      await admin.query("CREATE SCHEMA " + schema);
      pool = new Pool({ connectionString: database, options: "-c search_path=" + schema });
      await migrate(pool);
      ref.store = new PgStore(pool);
    }
  });

  afterEach(async () => {
    await pool?.end();
    await admin?.query("DROP SCHEMA IF EXISTS " + schema + " CASCADE");
    await admin?.end();
  });
  return ref;
}

export const phone = "+201001234567";
export const contacts = { driver_name: "Driver", contacts: [{ phone, name: "Friend" }] };
export function input(kind = "crash") {
  return { client_id: randomUUID(), kind, t_event: 42, location: { lat: 12.34, lon: 56.78 } };
}

export function setup(store: Store) {
  let now = 123456789;
  const clock = () => now;
  const sms = new FakeSmsProvider();
  const push = new FakePushSender();
  const worker = new OutboxWorker(store, sms, push, clock);
  const { server } = createRelayServer({ store, sms, clock, limiter: new SlidingWindowLimiter(clock), opsToken: "ops" });

  // Drive the actual server listener without binding a network socket.
  const responses: number[] = [];
  async function call(method: string, path: string, status: number | number[], token?: string, data?: unknown) {
    const req = new IncomingMessage(new Socket());
    req.method = method;
    req.url = "/v2/" + path;
    if (token) req.headers.authorization = "Bearer " + token;
    if (data) {
      const raw = JSON.stringify(data);
      req.headers["content-length"] = String(Buffer.byteLength(raw));
      req.push(Buffer.from(raw));
    }
    req.push(null);
    const headers: Record<string, string> = {};
    let actual = 0;
    const raw = await new Promise<string>(resolve => server.emit("request", req, {
      setHeader(key: string, value: string) { headers[key] = value; },
      writeHead(code: number, h: object) { actual = code; Object.assign(headers, h); },
      end: resolve,
    }));
    responses.push(actual);
    expect(Array.isArray(status) ? status : [status], path).toContain(actual);
    const result = raw && JSON.parse(raw);
    if (actual >= 400) {
      expect(headers["content-type"]).toBe("application/problem+json");
      expect(result).toMatchObject({ status: actual, type: expect.any(String), title: expect.any(String) });
    }
    if (actual === 429) expect(Number(headers["Retry-After"])).toBeGreaterThan(0);
    return result;
  }
  async function signup() {
    const i = await call("POST", "installs", 201, undefined, { app_version: "2" });
    return i.install_id + "." + i.secret;
  }
  // The code each driver was handed, oldest first; the service sends no invitation itself.
  const codes: string[] = [];
  async function driver() {
    const token = await signup();
    const list = await call("PUT", "contacts", 200, token, contacts);
    codes.push(list.contacts[0].invite_code);
    return token;
  }
  async function verifyContact() {
    const token = await signup();
    await call("POST", "identity/otp", 202, token, { phone });
    const code = [...sms.sent.values()].at(-1)!.text.split(" ").pop();
    await call("POST", "identity/verify", 401, token, { phone, code: "000000" });
    const member = (await call("POST", "identity/verify", 200, token, { phone, code })).token;
    return member as string;
  }
  async function connect() {
    const invite = codes[0];
    const member = (await call("POST", "contacts/invites/" + invite + "/accept", 200, await signup())).token as string;
    await call("POST", "contacts/invites/" + invite + "/accept", 410, member);
    await call("PUT", "device-tokens", 204, member, { platform: "android", fcm_token: "device" });
    return member;
  }
  return { call, worker, sms, push, store, signup, driver, codes, connect, verifyContact, responses, advance: (ms: number) => now += ms };
}
