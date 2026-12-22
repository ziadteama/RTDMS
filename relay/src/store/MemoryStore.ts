import type { Store, Install, Job, Emergency, Changes } from "./Store.ts";

export class MemoryStore implements Store {
  private installs = new Map<string, Install>();
  private events = new Map<string, Emergency>();
  private jobs = new Map<string, Job>();

  async ready() { }
  async register(i: Install) { this.installs.set(i.id, structuredClone(i)); }
  async install(id: string) { return structuredClone(this.installs.get(id)); }
  async invited(hash: string) {
    return [...this.installs.values()].find(i => i.contacts.some(c => c.invite === hash))?.id;
  }
  async update<T>(id: string, edit: (i: Install) => T) {
    const i = structuredClone(this.installs.get(id)!);
    const result = edit(i);
    this.installs.set(id, i);
    return result;
  }
  async remove(id: string) {
    this.installs.delete(id);
    for (const i of this.installs.values()) {
      for (const c of i.contacts) if (c.member === id) {
        delete c.member;
        c.status = "invited";
      }
    }
    for (const e of this.events.values()) if (e.owner === id) this.drop(e.client_id);
  }
  private drop(id: string) {
    this.events.delete(id);
    for (const j of this.jobs.values()) if (j.event === id) this.jobs.delete(j.id);
  }
  async create(owner: string, id: string, build: Parameters<Store["create"]>[2]) {
    const existing = this.events.get(id);
    if (existing) return { event: structuredClone(existing), fresh: false };
    const { event, jobs } = build(structuredClone(this.installs.get(owner)!));
    this.events.set(id, structuredClone(event));
    for (const j of jobs) this.jobs.set(j.id, j);
    return { event, fresh: true };
  }
  async get(id: string) { return structuredClone(this.events.get(id)); }
  async inbox(member: string, since: number) {
    return structuredClone([...this.events.values()].filter(e =>
      e.created > since && e.recipients.some(r => r.member === member)));
  }
  async edit(id: string, change: (e: Emergency) => Changes) {
    const event = structuredClone(this.events.get(id));
    if (!event) return;
    const { finish, cancel, add } = change(event);
    if (finish && this.jobs.get(finish.id)?.attempts !== finish.attempts) return;
    if (finish) this.jobs.delete(finish.id);
    if (cancel) this.drop(id);
    for (const j of add ?? []) this.jobs.set(j.id, j);
    this.events.set(id, structuredClone(event));
    return event;
  }
  async claim(now: number) {
    const j = [...this.jobs.values()].find(j => j.due <= now);
    if (!j) return;
    j.due = now + 60000;
    j.attempts++;
    return structuredClone(j);
  }
  async purge(coords: number, metadata: number) {
    for (const e of this.events.values()) {
      if (e.created <= coords) e.location = null;
      if (e.created <= metadata) this.drop(e.client_id);
    }
  }
}
