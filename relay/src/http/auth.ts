import { createHash, timingSafeEqual } from "node:crypto";
import type { Store } from "../store/Store.ts";
import { isValidUuid } from "../domain/validate.ts";

export function digest(value: string) {
  return createHash("sha256").update(value).digest("hex");
}

export function matches(secret: string, hash: string) {
  return timingSafeEqual(Buffer.from(digest(secret)), Buffer.from(hash));
}

export async function authenticate(store: Store, header = "", now = Date.now()) {
  const match = /^Bearer ([\da-f-]+)\.([\w-]+)$/i.exec(header);
  if (!match || !isValidUuid(match[1])) return;
  const install = await store.install(match[1].toLowerCase());
  if (matches(match[2]!, install?.hash ?? "0".repeat(64))) return install && { install, contactOnly: false };
  if (install?.contactHash && matches(match[2]!, install.contactHash) && now < (install.until ?? 0))
    return { install, contactOnly: true };
}
