import { generateKeyPairSync, verify } from "node:crypto";
import { createServer, type IncomingMessage } from "node:http";
import { expect, test } from "vitest";
import { FcmSender, configuredFcm } from "../src/transport/fcm.ts";
import { FakeSmsProvider, pushPayload } from "../src/transport/channels.ts";
import { OutboxWorker } from "../src/service/outboxWorker.ts";
import { MemoryStore } from "../src/store/MemoryStore.ts";
import { DAY } from "../src/store/Store.ts";
import { buildEmergency } from "../src/service/emergencies.ts";

async function read(req: IncomingMessage) {
  const chunks = [];
  for await (const part of req) chunks.push(part as Buffer);
  return Buffer.concat(chunks).toString();
}

test("FCM signs, caches and refreshes OAuth, retries transient errors and removes unregistered tokens", async () => {
  const { privateKey, publicKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
  let now = Date.now();
  let oauth = "";
  const assertions: string[] = [];
  const requests: { bearer?: string; message: unknown }[] = [];
  const statuses = [200, 200, 503, 404, 403];
  const server = createServer(async (req, res) => {
    res.setHeader("content-type", "application/json");
    const raw = await read(req);
    if (req.url === "/token") {
      assertions.push(new URLSearchParams(raw).get("assertion") ?? "");
      return res.end(JSON.stringify({ access_token: "test-" + assertions.length, expires_in: 60 }));
    }
    requests.push({ bearer: req.headers.authorization, message: JSON.parse(raw).message });
    res.statusCode = statuses.shift()!;
    res.end(JSON.stringify(res.statusCode === 404 ?
      { error: { details: [{ errorCode: "UNREGISTERED" }] } } : {}));
  });
  await new Promise<void>((resolve, reject) => {
    server.on("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  try {
    const address = server.address();
    if (!address || typeof address === "string") throw Error("No HTTP listener");
    const base = "http://127.0.0.1:" + address.port;
    oauth = base + "/token";
    const push = new FcmSender(JSON.stringify({
      type: "service_account", project_id: "test-project", client_email: "test@example.invalid",
      private_key: privateKey.export({ format: "pem", type: "pkcs8" }),
    }), { oauth, fcm: base }, () => now);
    await Promise.all([push.send("one", "device", pushPayload("client")), push.send("two", "device", pushPayload("client"))]);
    expect(assertions).toHaveLength(1);
    const [header, payload, sig] = assertions[0]!.split(".") as [string, string, string];
    expect(verify("RSA-SHA256", Buffer.from(header + "." + payload), publicKey, Buffer.from(sig, "base64url"))).toBe(true);
    expect(JSON.parse(Buffer.from(payload, "base64url").toString())).toMatchObject({
      aud: oauth, iss: "test@example.invalid", scope: "https://www.googleapis.com/auth/firebase.messaging",
      iat: Math.floor(now / 1000), exp: Math.floor(now / 1000) + 3600,
    });
    expect(requests[0]).toEqual({
      bearer: "Bearer test-1",
      message: {
        token: "device", data: { client_id: "client" }, notification: { title: "Sahi emergency alert" },
        android: { priority: "HIGH", ttl: "120s", notification: { channel_id: "sahi-emergency", tag: "client" } },
      },
    });
    now += 60000;
    const store = new MemoryStore();
    await store.register({ id: "member", hash: "", driver: "", contacts: [], verified: "+12345678", until: now + DAY, token: "device" });
    await store.register({ id: "owner", hash: "", driver: "Private", contacts: [
      { id: "contact", status: "accepted", invite: "", expires: 0, name: "Private", member: "member", phone: "+12345678" },
    ] });
    const worker = new OutboxWorker(store, new FakeSmsProvider(), push, () => now);
    const create = (id: string) => store.create("owner", id, driver => buildEmergency(driver, {
      client_id: id, kind: "manual", t_event: now, location: { lat: 12, lon: 34 }, channels: ["push"],
    }, now));
    await create("event");
    await worker.runOnce();
    expect(assertions).toHaveLength(2);
    expect((await store.get("event"))?.recipients[0]?.push.state).toBe("queued");
    expect(await worker.runOnce()).toBe(false);
    now += 1000;
    await worker.runOnce();
    expect((await store.get("event"))?.recipients[0]?.push.state).toBe("undeliverable");
    expect((await store.install("member"))?.token).toBeUndefined();
    await store.update("member", i => { i.token = "new-device"; });
    await create("event2");
    await worker.runOnce();
    expect((await store.get("event2"))?.recipients[0]?.push.state).toBe("failed");
    expect((await store.install("member"))?.token).toBe("new-device");
    expect(await worker.runOnce()).toBe(false);
  } finally {
    await new Promise<void>(resolve => server.close(() => resolve()));
  }
});

test("FCM rejects missing, unreadable and malformed credentials without exposing them", () => {
  expect(configuredFcm({})).toBeUndefined();
  expect(configuredFcm({ GOOGLE_APPLICATION_CREDENTIALS: "/dev/null/missing" })).toBeUndefined();
  expect(configuredFcm({ FCM_SERVICE_ACCOUNT_JSON: "{\"private_key\":\"invalid\"}" })).toBeUndefined();
});
