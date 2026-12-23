import { createHash } from "node:crypto";
import { describe, expect, test, vi } from "vitest";
import { digest } from "../src/http/auth.ts";
import { DAY } from "../src/store/Store.ts";
import { database, useStore, setup, contacts, phone, input } from "./harness.ts";

describe.each(["memory", "postgres"])("%s relay", backend => {
  const ref = useStore(backend);
  const check = test.skipIf(backend === "postgres" && !database);
  check("install credentials are hashed, validated and revoked", async () => {
    const { call, signup, store } = setup(ref.store);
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

  check.each(["manual", "crash", "unresponsive"])("concurrent %s is idempotent and isolated", async kind => {
    const { call, driver, signup, worker, sms, responses } = setup(ref.store);
    const token = await driver();
    const event = input(kind);
    sms.sent.clear();
    responses.length = 0;
    const [a, b] = await Promise.all([1, 2].map(() => call("POST", "emergencies", [201, 200], token, event)));
    expect(responses.sort()).toEqual([200, 201]);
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

  check("independent deliveries, private push, human acknowledgement and retraction", async () => {
    const { call, driver, connect, worker, sms, push } = setup(ref.store);
    const token = await driver();
    const member = await connect();
    const list = await call("PUT", "contacts", 200, token, {
      ...contacts, contacts: [
        ...contacts.contacts, { phone: "+12345678", name: "Other" }]
    });
    expect(list.contacts[0]).toMatchObject({ has_app: true, status: "accepted" });
    expect(sms.sent.size).toBe(0);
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

  check("cancel suppresses pending sends", async () => {
    const { driver, worker, call } = setup(ref.store);
    const token = await driver();
    const event = input();
    await call("POST", "emergencies", 201, token, event);
    expect((await call("POST", "emergencies/" + event.client_id + "/cancel", 200, token)).status).toBe("resolved");
    expect(await worker.runOnce()).toBe(false);
  });

  check("retry only after backoff, with the same key", async () => {
    const { driver, sms, worker, call, advance } = setup(ref.store);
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

  check("hard read and send cutoff, scheduler purges at both boundaries", async () => {
    const { driver, call, advance, store, worker, sms } = setup(ref.store);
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

  check("limits and duplicate exemption", async () => {
    const { driver, signup, call, advance } = setup(ref.store);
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

  check("validation and readiness", async () => {
    const { signup, call, store } = setup(ref.store);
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

  check("in-flight SMS is included in retraction", async () => {
    const { driver, sms, worker, call } = setup(ref.store);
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
    expect([...sms.sent.values()].at(-1)?.text).toContain("The driver is OK");
  });

  check("contact credentials cannot act for the driver and removal revokes access", async () => {
    const { driver, connect, call } = setup(ref.store);
    const token = await driver();
    const member = await connect();
    await call("DELETE", "installs/me", 401, member);
    const event = input();
    await call("POST", "emergencies", 201, token, event);
    await call("PUT", "contacts", 200, token, { driver_name: "Driver", contacts: [] });
    await call("GET", "emergencies/" + event.client_id, 404, member);
    expect((await call("GET", "inbox", 200, member)).emergencies).toEqual([]);
  });

  check("decline spends the invite and preserves active SMS coverage", async () => {
    const { call, driver, codes, verifyContact, sms, push, worker } = setup(ref.store);
    const owner = await driver();
    const code = codes[0]!;
    expect(code).toMatch(/^[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{10}$/);
    const contact = await verifyContact();
    const path = "contacts/invites/" + code.toLowerCase();
    expect(await call("POST", path + "/decline", 200, contact)).toEqual({ status: "declined" });
    await call("POST", path + "/accept", 410, contact);
    const list = await call("PUT", "contacts", 200, owner, contacts);
    expect(list.contacts[0]).toMatchObject({ status: "declined", has_app: false });
    const event = input();
    sms.sent.clear();
    await call("POST", "emergencies", 201, owner, event);
    await call("GET", "emergencies/" + event.client_id, 404, contact);
    while (await worker.runOnce()) { /* drain */ }
    expect(sms.sent.size).toBe(1);
    expect(push.sent.size).toBe(0);
  });

  check("one-driver and all-driver opt-outs block queued push and reads", async () => {
    const { call, driver, codes, connect, sms, worker, push } = setup(ref.store);
    const first = await driver();
    const contact = await connect();
    const second = await driver();
    await call("POST", "contacts/invites/" + codes[1] + "/accept", 200, contact);
    const a = input();
    const b = input();
    await call("POST", "emergencies", 201, first, a);
    await call("POST", "emergencies", 201, second, b);
    await call("POST", "contacts/opt-out", 204, contact, { driver_id: first.split(".")[0] });
    await call("GET", "emergencies/" + a.client_id, 404, contact);
    await call("GET", "emergencies/" + b.client_id, 200, contact);
    await call("POST", "contacts/opt-out", 204, contact, {});
    await call("GET", "emergencies/" + b.client_id, 404, contact);
    expect((await call("PUT", "contacts", 200, first, contacts)).contacts[0].status).toBe("opted_out");
    sms.sent.clear();
    while (await worker.runOnce()) { /* drain */ }
    expect(sms.sent.size).toBe(2);
    expect(push.sent.size).toBe(0);
  });

  check("sharing, disabling, re-adding and revoking preserve consent boundaries", async () => {
    const { call, driver, connect, sms, store } = setup(ref.store);
    const owner = await driver();
    const member = await connect();
    const shared = { ...contacts, driver_phone: "+201555555555" };
    const list = await call("PUT", "contacts", 200, owner, shared);
    const event = input();
    const path = "emergencies/" + event.client_id;
    const count = sms.sent.size;
    expect(await call("POST", "emergencies", 201, owner, event)).not.toHaveProperty("driver_phone");
    expect((await call("GET", path, 200, member)).driver_phone).toBe(shared.driver_phone);
    expect((await call("GET", "inbox", 200, member)).emergencies[0].driver_phone).toBe(shared.driver_phone);
    await call("PUT", "contacts", 200, owner, { ...contacts, contacts: [{ ...contacts.contacts[0], active: false }] });
    await call("GET", path, 404, member);
    await call("PUT", "contacts", 200, owner, { ...contacts, contacts: [{ ...contacts.contacts[0], active: true, sms_only: true }] });
    await call("GET", path, 404, member);
    await call("PUT", "contacts", 200, owner, { ...contacts, contacts: [] });
    const restored = await call("PUT", "contacts", 200, owner, {
      ...contacts, driver_phone: null, contacts: [{ ...contacts.contacts[0], sms_only: false }],
    });
    expect(restored.contacts[0]).toMatchObject({ status: "accepted", has_app: true });
    expect(sms.sent.size).toBe(count);
    expect(await call("GET", path, 200, member)).not.toHaveProperty("driver_phone");
    expect(await call("POST", "contacts/" + list.contacts[0].id + "/revoke", 200, owner))
      .toMatchObject({ status: "invalid", revoked: true });
    await call("GET", path, 404, member);
    expect((await call("PUT", "contacts", 200, owner, shared)).contacts[0].revoked).toBe(true);
    await call("DELETE", "installs/me", 204, owner);
    expect(await store.install(owner.split(".")[0]!)).toBeUndefined();
  });

  check("legacy codes work and accept and decline share daily attempt budgets", async () => {
    const { call, driver, verifyContact, advance } = setup(ref.store);
    const owner = await driver();
    const code = "ab".repeat(24);
    await ref.store.update(owner.split(".")[0]!, i => { i.contacts[0]!.invite = digest(code); });
    const members = [await verifyContact(), await verifyContact(), await verifyContact()];
    for (const member of members.slice(0, 2)) {
      for (let n = 0; n < 10; n++) {
        await call("POST", "contacts/invites/0000000000/" + (n % 2 ? "accept" : "decline"), 404, member);
      }
      await call("POST", "contacts/invites/" + code + "/accept", 429, member);
    }
    await call("POST", "contacts/invites/" + code + "/accept", 429, members[2]);
    advance(DAY);
    await call("POST", "contacts/invites/" + code + "/accept", 200, members[2]);
  });

  check("phone delivery reported before handoff suppresses the cloud SMS", async () => {
    const { call, driver, sms, worker } = setup(ref.store);
    const owner = await driver();
    const event = input();
    const created = await call("POST", "emergencies", 201, owner, event);
    const path = "emergencies/" + event.client_id;
    const phone_sms = [{ contact_id: created.contacts[0].contact_id, state: "delivered" }];
    await call("POST", path + "/facts", 200, owner, { phone_sms });
    sms.sent.clear();
    await worker.runOnce();
    expect(sms.sent.size).toBe(0);
    expect((await call("GET", path, 200, owner)).contacts[0]).toMatchObject({
      sms: { state: "not_applicable" }, phone_sms: "delivered",
    });
  });

  check("late facts are once-only and all clear corrects each eligible number once", async () => {
    const { call, signup, sms, worker, advance } = setup(ref.store);
    const owner = await signup();
    const p2 = "+201101234567";
    const p3 = "+201201234567";
    const list = await call("PUT", "contacts", 200, owner, {
      ...contacts, contacts: [...contacts.contacts, { phone: p2, name: "Two" }, { phone: p3, name: "Three" }],
    });
    sms.sent.clear();
    const event = { ...input(), location: null, channels: ["push"] };
    const path = "emergencies/" + event.client_id;
    await call("POST", "emergencies", 201, owner, event);
    const location = { lat: 12.34, lon: 56.78, fix_at: 123456789 };
    await call("POST", path + "/facts", 400, owner, { location: { lat: 100, lon: 0 } });
    expect((await call("POST", path + "/facts", 200, owner, { location })).location).toEqual(location);
    await call("POST", path + "/facts", 200, owner, { location });
    await call("POST", path + "/facts", 409, owner, { location: { ...location, lat: 42 } });
    const phone_sms = [
      { contact_id: list.contacts[0].id, state: "unknown" },
      { contact_id: list.contacts[1].id, state: "sent", all_clear: "sent" },
      { contact_id: list.contacts[2].id, state: "failed" },
    ];
    await call("POST", path + "/cancel", 200, owner);
    await call("POST", path + "/retract", 200, owner, { phone_sms });
    await call("POST", path + "/retract", 200, owner, { phone_sms });
    while (await worker.runOnce()) { /* drain */ }
    expect([...sms.sent.values()].map(m => m.phone)).toEqual([phone]);
    advance(DAY);
    await call("POST", path + "/facts", 410, owner, { location });
  });
});
