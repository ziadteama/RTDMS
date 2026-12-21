import { randomUUID } from "node:crypto";
import { DAY, type Emergency, type Input, type Install, type Job, type Recipient } from "../store/Store.ts";
import { fail } from "../http/problem.ts";

function jobsFor(event: Emergency, due: number, retract: boolean) {
  const jobs: Job[] = [];
  for (const r of event.recipients) {
    for (const channel of event.channels) {
      const state = r[channel].state;
      if (retract ? ["sent", "delivered", "unknown"].includes(state) : state === "queued") {
        jobs.push({ id: randomUUID(), event: event.client_id, target: r.contact_id, channel, retract, due, attempts: 0 });
      }
    }
  }
  return jobs;
}

export function buildEmergency(driver: Install, input: Input, now: number) {
  const recipients: Recipient[] = driver.contacts
    .filter(c => c.status === "invited" || c.status === "accepted")
    .map(c => ({
      contact_id: c.id, phone: c.phone, member: c.member, acknowledgements: [],
      sms: { state: input.channels.includes("sms") ? "queued" : "not_applicable" },
      push: { state: c.member && input.channels.includes("push") ? "queued" : "not_applicable" },
    }));
  if (!recipients.length || !input.channels.length) fail(422, "no_recipients");
  const event: Emergency = {
    ...input, owner: driver.id, driver_name: driver.driver,
    created: now, status: "active", recipients
  };
  return { event, jobs: jobsFor(event, now, false) };
}

export function stop(event: Emergency, retract: boolean, now: number) {
  if (event.status === "retracted" || (!retract && event.status === "resolved")) return {};
  event.status = retract ? "retracted" : "resolved";
  for (const r of event.recipients) {
    for (const channel of event.channels) {
      if (r[channel].state === "queued") r[channel].state = "not_applicable";
    }
  }
  return { cancel: true, add: retract ? jobsFor(event, now, true) : [] };
}

export function present(e: Emergency, viewer: string, now: number) {
  const expiry = e.created + DAY;
  if (e.created + 30 * DAY <= now) fail(404, "not_found");
  return {
    client_id: e.client_id, kind: e.kind, status: e.status, driver_name: e.driver_name,
    created_at: new Date(e.created).toISOString(), coordinates_expire_at: new Date(expiry).toISOString(),
    location: now < expiry ? e.location : null,
    contacts: e.recipients.filter(r => e.owner === viewer || r.member === viewer)
      .map(r => ({
        contact_id: r.contact_id, phone_last4: r.phone.slice(-4), sms: r.sms, push: r.push,
        acknowledged: !!r.acknowledgements.length, acknowledgements: r.acknowledgements
      })),
  };
}
