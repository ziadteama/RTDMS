import { randomUUID } from "node:crypto";
import { expect, test } from "vitest";
import { otp } from "../src/service/contacts.ts";
import { MemoryStore } from "../src/store/MemoryStore.ts";
import { FakeSmsProvider } from "../src/transport/channels.ts";

test("asking for a code says so when no text can leave", async () => {
  const store = new MemoryStore();
  const id = randomUUID();
  await store.register({ id, hash: "", contacts: [], driver: "" } as never);
  await expect(otp(store, new FakeSmsProvider(false), id, "+201101234567", 0)).rejects.toMatchObject({ status: 503 });
});
