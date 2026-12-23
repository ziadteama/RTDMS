import { describe, expect, test } from "vitest";
import { DAY } from "../src/store/Store.ts";
import { database, useStore, setup, contacts, input } from "./harness.ts";

describe.each(["memory", "postgres"])("%s relay", backend => {
  const ref = useStore(backend);
  const check = test.skipIf(backend === "postgres" && !database);
  check("sends no invitation text and hands the code to the driver exactly once", async () => {
    const { call, signup, sms, store } = setup(ref.store);
    const owner = await signup();
    const first = (await call("PUT", "contacts", 200, owner, contacts)).contacts[0];
    expect(first.invite_code).toMatch(/^[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{10}$/);
    expect(first.invite_expires_at).toBe(new Date(123456789 + 7 * DAY).toISOString());
    const again = (await call("PUT", "contacts", 200, owner, contacts)).contacts[0];
    expect(again).not.toHaveProperty("invite_code");
    expect(again).not.toHaveProperty("invite_expires_at");
    expect(sms.sent.size).toBe(0);
    expect(JSON.stringify(await store.install(owner.split(".")[0]!))).not.toContain(first.invite_code);
  });

  check("a plain install accepts, is verified for that number and does not lapse", async () => {
    const { call, signup, driver, codes, worker, push, advance } = setup(ref.store);
    const owner = await driver();
    const plain = await signup();
    const accepted = await call("POST", "contacts/invites/" + codes[0] + "/accept", 200, plain);
    expect(accepted).toMatchObject({ driver_id: owner.split(".")[0], driver_name: "Driver", status: "accepted" });
    expect(Date.parse(accepted.expires_at)).toBeGreaterThan(123456789 + 3650 * DAY);
    await call("PUT", "device-tokens", 204, accepted.token, { platform: "android", fcm_token: "device" });
    advance(200 * DAY);
    expect((await call("PUT", "contacts", 200, owner, contacts)).contacts[0].has_app).toBe(true);
    await call("POST", "emergencies", 201, owner, input());
    while (await worker.runOnce()) { /* drain */ }
    expect(push.sent.size).toBe(1);
    expect((await call("GET", "inbox", 200, accepted.token)).emergencies).toHaveLength(1);
    expect((await call("GET", "inbox", 200, plain)).emergencies).toHaveLength(1);
  });

  check("the same install can accept again after a lost reply; nobody else can", async () => {
    const { call, signup, driver, codes, advance } = setup(ref.store);
    await driver();
    const path = "contacts/invites/" + codes[0];
    const plain = await signup();
    const lost = (await call("POST", path + "/accept", 200, plain)).token;
    const { token } = await call("POST", path + "/accept", 200, plain);
    await call("GET", "inbox", 200, token);
    await call("GET", "inbox", 401, lost);
    await call("POST", path + "/accept", 410, await signup());
    await call("POST", path + "/decline", 410, plain);
    advance(7 * DAY);
    await call("POST", path + "/accept", 410, plain);
  });

  check("an install verified for one number cannot take another's invitation", async () => {
    const { call, signup, driver, codes } = setup(ref.store);
    await driver();
    const member = (await call("POST", "contacts/invites/" + codes[0] + "/accept", 200, await signup())).token;
    const other = await signup();
    const list = await call("PUT", "contacts", 200, other, { driver_name: "Two", contacts: [{ name: "X", phone: "+201111111111" }] });
    const path = "contacts/invites/" + list.contacts[0].invite_code;
    await call("POST", path + "/accept", 409, member);
    await call("POST", path + "/decline", 409, member);
    await call("POST", path + "/accept", 200, await signup());
  });

  check("a fresh code replaces the old one, also after expiry", async () => {
    const { call, signup, driver, codes, advance } = setup(ref.store);
    const owner = await driver();
    const id = (await call("PUT", "contacts", 200, owner, contacts)).contacts[0].id;
    const second = await call("POST", "contacts/" + id + "/invite", 200, owner);
    expect(second.invite_code).not.toBe(codes[0]);
    const member = await signup();
    await call("POST", "contacts/invites/" + codes[0] + "/accept", 404, member);
    advance(7 * DAY);
    await call("POST", "contacts/invites/" + second.invite_code + "/accept", 410, member);
    const third = await call("POST", "contacts/" + id + "/invite", 200, owner);
    await call("POST", "contacts/invites/" + third.invite_code + "/accept", 200, member);
    await call("POST", "contacts/" + id + "/invite", 409, owner);
  });

  check("accepting a second driver with the contact token keeps that token", async () => {
    const { call, signup, driver, codes } = setup(ref.store);
    await driver();
    await driver();
    const first = (await call("POST", "contacts/invites/" + codes[0] + "/accept", 200, await signup())).token;
    const second = await call("POST", "contacts/invites/" + codes[1] + "/accept", 200, first);
    expect(second.token).toBe(first);
    await call("GET", "inbox", 200, first);
  });

  check("only an explicit invite brings back a declined, opted-out or revoked person", async () => {
    const { call, signup, driver, codes } = setup(ref.store);
    const owner = await driver();
    const stranger = await signup();
    const member = await signup();
    await call("POST", "contacts/invites/" + codes[0] + "/decline", 200, member);
    const row = async () => (await call("PUT", "contacts", 200, owner, contacts)).contacts[0];
    const { id } = await row();
    await call("POST", "contacts/" + id + "/invite", 404, stranger);
    const invite = async () => (await call("POST", "contacts/" + id + "/invite", 200, owner)).invite_code;
    expect((await row()).status).toBe("declined");
    let token = (await call("POST", "contacts/invites/" + await invite() + "/accept", 200, member)).token;
    await call("POST", "contacts/opt-out", 204, token, {});
    expect(await row()).not.toHaveProperty("invite_code");
    const fresh = await invite();
    // Invited again, but nothing is active until they accept.
    expect(await row()).toMatchObject({ status: "invited", has_app: false });
    token = (await call("POST", "contacts/invites/" + fresh + "/accept", 200, member)).token;
    await call("POST", "contacts/" + id + "/revoke", 200, owner);
    await call("POST", "contacts/invites/" + await invite() + "/accept", 200, member);
    expect(await row()).toMatchObject({ status: "accepted", revoked: false });
  });

  check("a switched-off contact gets no code, and fresh codes are rate limited", async () => {
    const { call, signup, advance } = setup(ref.store);
    const owner = await signup();
    const off = { ...contacts, contacts: [{ ...contacts.contacts[0], active: false }] };
    const list = await call("PUT", "contacts", 200, owner, off);
    expect(list.contacts[0]).not.toHaveProperty("invite_code");
    const path = "contacts/" + list.contacts[0].id + "/invite";
    await call("POST", path, 409, owner);
    for (let n = 0; n < 9; n++) await call("POST", path, 409, owner);
    await call("POST", path, 429, owner);
    advance(3600000);
    const on = { ...contacts, contacts: [{ ...contacts.contacts[0], active: true }] };
    expect((await call("PUT", "contacts", 200, owner, on)).contacts[0].invite_code).toBeTruthy();
  });

  check("seeing a code does not let a driver opt the number out of other drivers", async () => {
    const { call, signup, driver, codes } = setup(ref.store);
    await driver();
    const otherDriver = await driver();
    await call("POST", "contacts/invites/" + codes[1] + "/accept", 200, await signup());
    // The first driver accepts their own code on a phone of theirs.
    const own = (await call("POST", "contacts/invites/" + codes[0] + "/accept", 200, await signup())).token;
    await call("POST", "contacts/opt-out", 204, own, {});
    expect((await call("PUT", "contacts", 200, otherDriver, contacts)).contacts[0])
      .toMatchObject({ status: "accepted", has_app: false });
  });
});
