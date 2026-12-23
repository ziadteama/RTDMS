import { INVITE_WINDOW, inviteBudget } from "../domain/limiter.ts";
import { DAY } from "./Store.ts";
import { fail } from "../http/problem.ts";
import { optOutInProfile, unlinkInstall } from "../service/relationships.ts";
import type { Pool, PoolClient } from "pg";
import type { Store, Install, Job, Emergency, Changes } from "./Store.ts";
import { transaction } from "./migrate.ts";

const select = "SELECT details || jsonb_build_object('location',location) AS event FROM emergencies";

async function enqueue(db: PoolClient, jobs: Job[]) {
  for (const j of jobs) {
    await db.query("INSERT INTO outbox(id,event,target,channel,retract,due,attempts) VALUES ($1,$2,$3,$4,$5,$6,$7)",
      [j.id, j.event, j.target, j.channel, j.retract, j.due, j.attempts]);
  }
}

async function lockInstall(db: PoolClient, id: string): Promise<Install> {
  const row = (await db.query<{ profile: Install }>("SELECT profile FROM installations WHERE id=$1 FOR UPDATE", [id])).rows[0];
  if (!row) fail(404, "not_found");
  return row.profile;
}

export class PgStore implements Store {
  private readonly pool: Pool;
  constructor(pool: Pool) { this.pool = pool; }

  async ready() { await this.pool.query("SELECT 1 FROM installations LIMIT 1"); }
  async register(i: Install) {
    await this.pool.query("INSERT INTO installations(id,profile) VALUES ($1,$2)", [i.id, i]);
  }
  async remove(id: string) {
    await transaction(this.pool, async db => {
      await db.query("DELETE FROM installations WHERE id=$1", [id]);
      await db.query("DELETE FROM invite_attempts WHERE key=$1", ["install:" + id]);
      const drivers = await db.query<{ profile: Install }>(
        "SELECT profile FROM installations WHERE profile->'contacts' @> $1 OR profile->'archived' @> $1 ORDER BY id FOR UPDATE",
        [JSON.stringify([{ member: id }])]);
      for (const { profile } of drivers.rows) {
        unlinkInstall(profile, id);
        await db.query("UPDATE installations SET profile=$2 WHERE id=$1", [profile.id, profile]);
      }
    });
  }
  async install(id: string): Promise<Install | undefined> {
    return (await this.pool.query("SELECT profile FROM installations WHERE id=$1", [id])).rows[0]?.profile;
  }
  async invited(hash: string): Promise<string | undefined> {
    return (await this.pool.query("SELECT id FROM installations WHERE profile->'contacts' @> $1",
      [JSON.stringify([{ invite: hash }])])).rows[0]?.id;
  }
  async inviteAttempt(install: string, source: string, now: number) {
    return transaction(this.pool, async db => {
      const keys = ["install:" + install, "ip:" + source];
      const histories = [];
      for (const key of keys) {
        const { rows } = await db.query<{ attempts: number[] }>(
          "INSERT INTO invite_attempts(key) VALUES ($1) ON CONFLICT (key) DO UPDATE SET key=EXCLUDED.key RETURNING attempts", [key]);
        histories.push(rows[0]!.attempts);
      }
      const result = inviteBudget(histories[0]!, histories[1]!, now);
      if (result.retry) return result.retry;
      await db.query("UPDATE invite_attempts SET attempts=$2 WHERE key=$1", [keys[0], JSON.stringify(result.perInstall)]);
      await db.query("UPDATE invite_attempts SET attempts=$2 WHERE key=$1", [keys[1], JSON.stringify(result.perIp)]);
    });
  }
  async optOut(member: string, driver?: string) {
    return transaction(this.pool, async db => {
      const drivers = await db.query<{ profile: Install }>(`
        SELECT profile FROM installations
        WHERE ($2::uuid IS NULL OR id=$2)
        AND (profile->'contacts' @> $1 OR profile->'archived' @> $1)
        ORDER BY id FOR UPDATE`, [JSON.stringify([{ member }]), driver ?? null]);
      for (const { profile } of drivers.rows) {
        optOutInProfile(profile, member);
        await db.query("UPDATE installations SET profile=$2 WHERE id=$1", [profile.id, profile]);
      }
      return drivers.rows.length > 0;
    });
  }
  async update<T>(id: string, edit: (i: Install) => T) {
    return transaction(this.pool, async db => {
      const i = await lockInstall(db, id);
      const result = edit(i);
      await db.query("UPDATE installations SET profile=$2 WHERE id=$1", [id, i]);
      return result;
    });
  }
  async create(owner: string, id: string, build: Parameters<Store["create"]>[2]) {
    return transaction(this.pool, async db => {
      await db.query("SELECT pg_advisory_xact_lock(hashtextextended($1,0))", [id]);
      const existing = (await db.query<{ event: Emergency }>(select + " WHERE client_id=$1", [id])).rows[0];
      if (existing) return { event: existing.event, fresh: false };
      const { event, jobs } = build(await lockInstall(db, owner));
      const { location, ...details } = event;
      await db.query("INSERT INTO emergencies(client_id,owner,created,location,details) VALUES ($1,$2,$3,$4,$5)",
        [id, owner, event.created, location, details]);
      await enqueue(db, jobs);
      return { event, fresh: true };
    });
  }
  async get(id: string) {
    return (await this.pool.query<{ event: Emergency }>(select + " WHERE client_id=$1", [id])).rows[0]?.event;
  }
  async inbox(member: string, since: number) {
    const result = await this.pool.query<{ event: Emergency }>(
      select + " WHERE created>$1 AND details->'recipients' @> $2", [since, JSON.stringify([{ member }])]);
    return result.rows.map(r => r.event);
  }
  async edit(id: string, change: (e: Emergency) => Changes) {
    return transaction(this.pool, async db => {
      const event = (await db.query<{ event: Emergency }>(select + " WHERE client_id=$1 FOR UPDATE", [id])).rows[0]?.event;
      if (!event) return;
      const { finish, cancel, add } = change(event);
      if (finish && !(await db.query("DELETE FROM outbox WHERE id=$1 AND attempts=$2",
        [finish.id, finish.attempts])).rowCount) return;
      if (cancel) await db.query("DELETE FROM outbox WHERE event=$1", [id]);
      await enqueue(db, add ?? []);
      await db.query("UPDATE emergencies SET details=$2::jsonb - 'location', location=$3 WHERE client_id=$1", [id, event, event.location]);
      return event;
    });
  }
  async claim(now: number) {
    const result = await this.pool.query<Job>(`
      UPDATE outbox SET attempts=attempts+1,due=$2
      WHERE id=(SELECT id FROM outbox WHERE due <= $1 ORDER BY due LIMIT 1 FOR UPDATE SKIP LOCKED)
      RETURNING id,event,target,channel,retract,attempts,due::float8`, [now, now + 60000]);
    return result.rows[0];
  }
  async purge(coords: number, metadata: number) {
    await this.pool.query("UPDATE emergencies SET location=NULL WHERE created <= $1 AND location IS NOT NULL", [coords]);
    await this.pool.query("DELETE FROM emergencies WHERE created <= $1", [metadata]);
    await this.pool.query(`
      DELETE FROM invite_attempts WHERE key IN (
        SELECT key FROM invite_attempts WHERE (attempts->>-1)::bigint <= $1 OR attempts = '[]'::jsonb
        FOR UPDATE SKIP LOCKED
      )`, [metadata + 30 * DAY - INVITE_WINDOW]);
  }
}
