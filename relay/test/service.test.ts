import { randomUUID, createHash } from "node:crypto";
import { IncomingMessage } from "node:http";
import { Socket } from "node:net";
import { expect, test, vi } from "vitest";
import { createRelayServer } from "../src/http/server.ts";
import { SlidingWindowLimiter } from "../src/domain/limiter.ts";
import { MemoryStore } from "../src/store/MemoryStore.ts";
import { DAY } from "../src/store/Store.ts";
import { FakeSmsProvider, FakePushSender } from "../src/transport/channels.ts";
import { OutboxWorker } from "../src/service/outboxWorker.ts";

const phone = "+201001234567";
const contacts = { driver_name: "Driver", contacts: [{ phone, name: "Friend" }] };
function input(kind = "crash") {
  return { client_id: randomUUID(), kind, t_event: 42, location: { lat: 12.34, lon: 56.78 } };
}

function setup() {
  let now = 123456789;
  const clock = () => now;
  const store = new MemoryStore();
  const sms = new FakeSmsProvider();
  const push = new FakePushSender();
  const worker = new OutboxWorker(store, sms, push, clock);
  const { server } = createRelayServer({ store, sms, clock, limiter: new SlidingWindowLimiter(clock), opsToken: "ops" });

  // Drive the actual server listener without binding a network socket.
  async function call(method: string, path: string, status: number, token?: string, data?: unknown) {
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
    expect(actual, path).toBe(status);
    const result = raw && JSON.parse(raw);
    if (status >= 400) {
      expect(headers["content-type"]).toBe("application/problem+json");
      expect(result).toMatchObject({ status, type: expect.any(String), title: expect.any(String) });
    }
    if (status === 429) expect(Number(headers["Retry-After"])).toBeGreaterThan(0);
    return result;
  }
  async function signup() {
    const i = await call("POST", "installs", 201, undefined, { app_version: "2" });
    return i.install_id + "." + i.secret;
  }
  async function driver() {
    const token = await signup();
    await call("PUT", "contacts", 200, token, contacts);
    return token;
  }
  async function connect() {
    const invite = [...sms.sent.values()][0]!.text.split(" ").pop();
    const token = await signup();
    await call("POST", "identity/otp", 202, token, { phone });
    const code = [...sms.sent.values()].at(-1)!.text.split(" ").pop();
    await call("POST", "identity/verify", 401, token, { phone, code: "000000" });
    const member = (await call("POST", "identity/verify", 200, token, { phone, code })).token;
    await call("POST", "contacts/invites/" + invite + "/accept", 200, member);
    await call("POST", "contacts/invites/" + invite + "/accept", 410, member);
    await call("PUT", "device-tokens", 204, member, { platform: "android", fcm_token: "device" });
    return member;
  }
  return { call, worker, sms, push, store, signup, driver, connect, advance: (ms: number) => now += ms };
}

test("install credentials are hashed, validated and revoked", async () => {
  const { call, signup, store } = setup();
  const token = await signup();
  const [id, secret] = token.split(".");
  expect(Buffer.from(secret!, "base64url")).toHaveLength(32);
  const stored = await store.install(id!);
  expect(stored?.hash).toBe(createHash("sha256").update(secret!).digest("hex"));
  expect(JSON.stringify(stored)).not.toContain(secret);
  await call("PUT", "contacts", 401);
  await call("PUT", "contacts", 401, token + "x", contacts);
  await call("PUT", "contacts", 200, token, contacts);
  await call("DELETE", "installs/me", 204, token);
  await call("DELETE", "installs/me", 401, token);
});

test.each(["manual", "crash", "unresponsive"])("concurrent %s is idempotent and isolated", async kind => {
  const { call, driver, signup, worker, sms } = setup();
  const token = await driver();
  const event = input(kind);
  sms.sent.clear();
  const [a, b] = await Promise.all([201, 200].map(s => call("POST", "emergencies", s, token, event)));
  expect(a).toEqual(b);
  expect(a.kind).toBe(kind);
  expect(a.contacts[0].push.state).toBe("not_applicable");
  const other = await signup();
  await call("POST", "emergencies", 404, other, event);
  await call("GET", "emergencies/" + event.client_id, 404, other);
  await worker.runOnce();
  expect(await worker.runOnce()).toBe(false);
  expect(sms.sent.size).toBe(1);
});

test("independent deliveries, private push, human acknowledgement and retraction", async () => {
  const { call, driver, connect, worker, sms, push } = setup();
  const token = await driver();
  const member = await connect();
  const list = await call("PUT", "contacts", 200, token, {
    ...contacts, contacts: [
      ...contacts.contacts, { phone: "+12345678", name: "Other" }]
  });
  expect(list.contacts[0]).toMatchObject({ has_app: true, status: "accepted" });
  expect(sms.sent.size).toBe(3);
  sms.sent.clear();
  const event = input();
  const path = "emergencies/" + event.client_id;
  await call("POST", "emergencies", 201, token, event);
  const send = vi.spyOn(sms, "send");
  await Promise.all(Array.from({ length: 5 }, () => worker.runOnce()));
  expect(send).toHaveBeenCalledTimes(2);
  expect([...push.sent.values()]).toEqual([{ token: "device", payload: { client_id: event.client_id, title: "Sahi emergency alert" } }]);
  expect((await call("GET", "inbox", 200, member)).emergencies).toHaveLength(1);
  const view = await call("GET", path, 200, member);
  expect(view.contacts).toHaveLength(1);
  expect(view.contacts[0].acknowledged).toBe(false);
  await call("POST", path + "/acknowledgements", 201, member, { kind: "seen" });
  const result = await call("GET", path, 200, token);
  expect(result.contacts[0]).toMatchObject({ sms: { state: "sent" }, push: { state: "sent" }, acknowledged: true });
  expect(result.contacts[1].acknowledged).toBe(false);
  for (let n = 0; n < 2; n++) await call("POST", path + "/retract", 200, token);
  while (await worker.runOnce()) { /* drain */ }
  expect(sms.sent.size).toBe(4);
  expect(push.sent.size).toBe(2);
});

test("cancel suppresses pending sends", async () => {
  const { driver, worker, call } = setup();
  const token = await driver();
  const event = input();
  await call("POST", "emergencies", 201, token, event);
  expect((await call("POST", "emergencies/" + event.client_id + "/cancel", 200, token)).status).toBe("resolved");
  expect(await worker.runOnce()).toBe(false);
});

test("retry only after backoff, with the same key", async () => {
  const { driver, sms, worker, call, advance } = setup();
  const token = await driver();
  sms.failures = 1;
  const send = vi.spyOn(sms, "send");
  await call("POST", "emergencies", 201, token, input());
  await worker.runOnce();
  advance(999);
  expect(await worker.runOnce()).toBe(false);
  advance(1);
  expect(await worker.runOnce()).toBe(true);
  expect(send.mock.calls[0]).toEqual(send.mock.calls[1]);
  expect(send).toHaveBeenCalledTimes(2);
});

test("hard read and send cutoff, scheduler purges at both boundaries", async () => {
  const { driver, call, advance, store, worker, sms } = setup();
  const token = await driver();
  const event = input();
  const path = "emergencies/" + event.client_id;
  await call("POST", "emergencies", 201, token, event);
  await call("POST", "internal/retention", 401, token);
  advance(DAY - 1);
  await call("POST", "internal/retention", 204, "ops");
  expect((await store.get(event.client_id))?.location).toEqual(event.location);
  advance(1);
  expect((await call("GET", path, 200, token)).location).toBeNull();
  await worker.runOnce();
  expect([...sms.sent.values()].at(-1)?.text).not.toContain("12.34");
  await call("POST", "internal/retention", 204, "ops");
  expect((await store.get(event.client_id))?.location).toBeNull();
  advance(29 * DAY);
  await call("POST", "internal/retention", 204, "ops");
  expect(await store.get(event.client_id)).toBeUndefined();
  await call("GET", path, 404, token);
});

test("limits and duplicate exemption", async () => {
  const { driver, signup, call, advance } = setup();
  const token = await driver();
  const e = input();
  for (let n = 0; n < 5; n++) await call("POST", "emergencies", 201, token, n ? input() : e);
  await call("POST", "emergencies", 429, token, input());
  await call("POST", "emergencies", 200, token, e);
  for (let n = 0; n < 9; n++) {
    await call("PUT", "contacts", 200, token, contacts);
    await signup();
  }
  await call("PUT", "contacts", 429, token, contacts);
  await call("POST", "installs", 429, undefined, { app_version: "2" });
  advance(3600000);
  await call("POST", "emergencies", 201, token, input());
});

test("validation and readiness", async () => {
  const { signup, call, store } = setup();
  const token = await signup();
  await call("POST", "emergencies", 422, token, input());
  await call("POST", "emergencies", 400, token, input("bad"));
  await call("PUT", "contacts", 400, token, { ...contacts, contacts: [{ name: "A", phone: "123" }] });
  await call("PUT", "contacts", 400, token, { ...contacts, contacts: Array(6).fill(contacts.contacts[0]) });
  await call("GET", "health", 200);
  await call("GET", "ready", 200);
  vi.spyOn(store, "ready").mockRejectedValueOnce(Error());
  await call("GET", "ready", 503);
});

test("in-flight SMS is included in retraction", async () => {
  const { driver, sms, worker, call } = setup();
  const token = await driver();
  const event = input();
  const path = "emergencies/" + event.client_id;
  await call("POST", "emergencies", 201, token, event);
  const send = vi.spyOn(sms, "send").mockImplementationOnce(async () => {
    await call("POST", path + "/retract", 200, token);
  });
  await worker.runOnce();
  expect(send).toHaveBeenCalledTimes(1);
  expect(await worker.runOnce()).toBe(true);
  expect([...sms.sent.values()].at(-1)?.text).toContain("False alarm");
});

test("contact credentials cannot act for the driver and removal revokes access", async () => {
  const { driver, connect, call } = setup();
  const token = await driver();
  const member = await connect();
  await call("DELETE", "installs/me", 401, member);
  const event = input();
  await call("POST", "emergencies", 201, token, event);
  await call("PUT", "contacts", 200, token, { driver_name: "Driver", contacts: [] });
  await call("GET", "emergencies/" + event.client_id, 404, member);
  expect((await call("GET", "inbox", 200, member)).emergencies).toEqual([]);
});
