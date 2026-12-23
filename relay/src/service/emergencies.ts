import { randomUUID } from "node:crypto";
import { DAY, type Emergency, type Input, type Install, type Job, type Recipient, type PhoneState } from "../store/Store.ts";
import { appAccess } from "./relationships.ts";
import { isValidUuid, parseLocation } from "../domain/validate.ts";
import { fail } from "../http/problem.ts";

function jobsFor(event: Emergency, due: number, retract: boolean) {
  const jobs: Job[] = [];
  for (const r of event.recipients) {
    for (const channel of ["sms", "push"] as const) {
      const state = r[channel].state;
      const correct = channel === "sms"
        ? (r.smsUncertain || mayHaveReached(state) || mayHaveReached(r.phone_sms))
          && !mayHaveReached(r.phone_all_clear)
        : r.pushUncertain || mayHaveReached(state);
      if (retract ? correct : state === "queued") {
        jobs.push({ id: randomUUID(), event: event.client_id, target: r.contact_id, channel, retract, due, attempts: 0 });
      }
    }
  }
  return jobs;
}

export function buildEmergency(driver: Install, input: Input, now: number) {
  const recipients: Recipient[] = driver.contacts
    .filter(c => c.active !== false)
    .map(c => ({
      contact_id: c.id, phone: c.phone, member: appAccess(c) ? c.member : undefined, acknowledgements: [],
      sms: { state: input.channels.includes("sms") ? "queued" : "not_applicable" },
      push: { state: appAccess(c) && input.channels.includes("push") ? "queued" : "not_applicable" },
    }));
  if (!recipients.length || !input.channels.length) fail(422, "no_recipients");
  const event: Emergency = {
    ...input, owner: driver.id, driver_name: driver.driver,
    created: now, locationAdded: !!input.location, status: "active", recipients
  };
  return { event, jobs: jobsFor(event, now, false) };
}

export function stop(event: Emergency, retract: boolean, now: number) {
  if (event.status === "retracted" || (!retract && event.status === "resolved")) return {};
  event.status = retract ? "retracted" : "resolved";
  if (retract) event.retractedAt = now;
  for (const r of event.recipients) {
    for (const channel of event.channels) {
      if (r[channel].state === "queued") r[channel].state = "not_applicable";
    }
  }
  return { cancel: true, add: retract ? jobsFor(event, now, true) : [] };
}

export function present(e: Emergency, viewer: string, now: number, driver?: Install) {
  const expiry = e.created + DAY;
  if (e.created + 30 * DAY <= now) fail(404, "not_found");
  return {
    client_id: e.client_id, kind: e.kind, status: e.status, driver_name: e.driver_name,
    created_at: new Date(e.created).toISOString(), coordinates_expire_at: new Date(expiry).toISOString(),
    location: now < expiry ? e.location : null,
    ...(driver ? { driver_id: driver.id, driver_phone: driver.driverPhone } : {}),
    contacts: e.recipients.filter(r => e.owner === viewer || r.member === viewer)
      .map(r => ({
        contact_id: r.contact_id, phone_last4: r.phone.slice(-4), sms: r.sms, push: r.push,
        ...(e.owner === viewer ? {
          phone_sms: r.phone_sms, phone_all_clear: r.phone_all_clear,
        } : {}),
        acknowledged: !!r.acknowledgements.length, acknowledgements: r.acknowledgements
      })),
  };
}

export function mayHaveReached(state: string | undefined) {
  return state === "sent" || state === "delivered" || state === "unknown";
}

function phoneState(state: unknown): state is PhoneState {
  return state === "sent" || state === "delivered" || state === "unknown" || state === "failed" || state === "not_applicable";
}

export function applyFacts(event: Emergency, body: Record<string, unknown>, now: number) {
  if (body.location !== undefined) {
    const location = parseLocation(body.location);
    if (!location) fail(400, "invalid_location");
    if (event.created + DAY - 60000 <= now) fail(410, "location_expired");
    if (event.location || event.locationAdded) {
      const old = event.location;
      if (!old || old.lat !== location.lat || old.lon !== location.lon || old.fix_at !== location.fix_at
        || old.accuracy_m !== location.accuracy_m) fail(409, "location_already_set");
    } else {
      if (event.status !== "active") fail(409, "emergency_closed");
      event.location = location;
      event.locationAdded = true;
    }
  }
  if (body.phone_sms === undefined) return;
  if (!Array.isArray(body.phone_sms) || body.phone_sms.length > 5) fail(400, "invalid_phone_sms");
  const seen = new Set<string>();
  for (const item of body.phone_sms) {
    if (!item || typeof item !== "object") fail(400, "invalid_phone_sms");
    const { contact_id, state, all_clear } = item as Record<string, unknown>;
    if (!isValidUuid(contact_id) || seen.has(contact_id) || !phoneState(state)
      || (all_clear !== undefined && !phoneState(all_clear))) fail(400, "invalid_phone_sms");
    seen.add(contact_id);
    const r = event.recipients.find(recipient => recipient.contact_id === contact_id);
    if (!r) fail(400, "invalid_phone_sms");
    if (event.status === "retracted" && (r.phone_sms !== state ||
      (all_clear !== undefined && r.phone_all_clear !== all_clear))) fail(409, "emergency_closed");
    r.phone_sms = state;
    if (all_clear !== undefined) r.phone_all_clear = all_clear;
  }
}
