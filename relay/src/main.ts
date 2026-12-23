import { Pool } from "pg";
import { config } from "./config.ts";
import { SlidingWindowLimiter } from "./domain/limiter.ts";
import { createRelayServer } from "./http/server.ts";
import { createConsoleLogger } from "./log/Logger.ts";
import { MemoryStore } from "./store/MemoryStore.ts";
import { PgStore } from "./store/PgStore.ts";
import { migrate } from "./store/migrate.ts";
import { FakeSmsProvider, FakePushSender } from "./transport/channels.ts";
import { configuredFcm } from "./transport/fcm.ts";
import { OutboxWorker } from "./service/outboxWorker.ts";
import { retention } from "./service/retention.ts";

const log = createConsoleLogger();
async function main() {
  const { database, port, opsToken, push } = config();
  const pushSender = push === "fcm" ? configuredFcm() : new FakePushSender(false);
  if (!pushSender) {
    log.error("fcm_credentials_invalid");
    process.exitCode = 1;
    return;
  }
  const pool = database ? new Pool({ connectionString: database, connectionTimeoutMillis: 5000 }) : undefined;
  if (pool) {
    pool.on("error", () => log.error("database_error"));
    await migrate(pool);
  } else log.warn("volatile_storage");
  const store = pool ? new PgStore(pool) : new MemoryStore();
  const sms = new FakeSmsProvider(false);
  const worker = new OutboxWorker(store, sms, pushSender);
  const server = createRelayServer({ store, sms, opsToken, limiter: new SlidingWindowLimiter() });
  await retention(store);
  await server.start(port);
  log.info("started");
  // Sweep one minute ahead so the next polling interval cannot extend the 24-hour ceiling.
  const sweep = setInterval(() => retention(store, Date.now, 60000).catch(() => log.error("retention_failed")), 30000);
  let closing = false;
  async function poll() {
    let busy = false;
    try { busy = await worker.runOnce(); } catch { log.error("worker_failed"); }
    if (!closing) setTimeout(poll, busy ? 0 : 500);
  }
  void poll();
  process.once("SIGTERM", async () => {
    closing = true;
    clearInterval(sweep);
    await server.close();
    await pool?.end();
  });
}
main().catch(() => {
  log.error("startup_failed");
  process.exit(1);
});
