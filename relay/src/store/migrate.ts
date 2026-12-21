import { readdir, readFile } from "node:fs/promises";
import type { Pool, PoolClient } from "pg";

export async function transaction<T>(pool: Pool, run: (db: PoolClient) => Promise<T>) {
  const db = await pool.connect();
  try {
    await db.query("BEGIN");
    const result = await run(db);
    await db.query("COMMIT");
    return result;
  } catch (error) {
    await db.query("ROLLBACK");
    throw error;
  } finally {
    db.release();
  }
}

export async function migrate(pool: Pool) {
  const dir = new URL("../../migrations/", import.meta.url);
  await transaction(pool, async db => {
    await db.query("SELECT pg_advisory_xact_lock(231082)");
    await db.query("CREATE TABLE IF NOT EXISTS schema_migrations (filename text PRIMARY KEY)");
    for (const file of (await readdir(dir)).filter(f => f.endsWith(".sql")).sort()) {
      if ((await db.query("SELECT 1 FROM schema_migrations WHERE filename=$1", [file])).rowCount) continue;
      await db.query(await readFile(new URL(file, dir), "utf8"));
      await db.query("INSERT INTO schema_migrations VALUES ($1)", [file]);
    }
  });
}
