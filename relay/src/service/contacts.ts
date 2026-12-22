import { randomBytes, randomInt, randomUUID } from "node:crypto";
import { DAY, type Store, type Install, type Emergency, type Contact } from "../store/Store.ts";
import { validateRegisterPayload, isValidPhone } from "../domain/validate.ts";
import type { SmsProvider } from "../transport/channels.ts";
import { digest, matches } from "../http/auth.ts";
import { appAccess, endRole } from "./relationships.ts";
import { fail } from "../http/problem.ts";

export async function replace(store: Store, sms: SmsProvider, id: string, body: unknown, now: number) {
  const parsed = validateRegisterPayload(body);
  if (!parsed.ok) fail(400, parsed.error);
  const { driverName, driverPhone, contacts } = parsed.data;
  const invites: { phone: string; code: string }[] = [];
  const current = await store.update(id, i => {
    i.driver = driverName;
    if (driverPhone === null) delete i.driverPhone;
    else if (driverPhone !== undefined) i.driverPhone = driverPhone;
    const previous = [...i.contacts, ...i.archived ?? []];
    i.contacts = contacts.map(c => {
      const old = previous.find(item => item.phone === c.phone);
      const next: Contact = old ? { ...old, ...c } : { ...c, id: randomUUID(), status: "invited", invite: "", expires: 0 };
      if (next.status === "invited" && !next.invite && next.active !== false && !next.sms_only) {
        // 32^10 = 2^50 possibilities. Over seven days: 70 tries per install and
        // 140 per IP, at most 140 / 2^50 (~1.25e-13) per IP for one invitation.
        const alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ";
        const code = Array.from(randomBytes(10), byte => alphabet[byte & 31]).join("");
        invites.push({ phone: c.phone, code });
        next.invite = digest(code);
        next.expires = now + 7 * DAY;
      }
      return next;
    });
    i.archived = previous.filter(c => c.status !== "invited" && !contacts.some(next => next.phone === c.phone));
    return i.contacts;
  });
  for (const { phone, code } of invites) {
    await sms.send(randomUUID(), phone, `${driverName} added you on Sahi. Invite code ${code}`);
  }
  return { contacts: await Promise.all(current.map(c => contactView(store, c, now))) };
}

async function contactView(store: Store, c: Contact, now: number) {
  const member = appAccess(c) ? await store.install(c.member!) : undefined;
  return {
    id: c.id, name: c.name, phone_last4: c.phone.slice(-4), status: c.status,
    active: c.active !== false, sms_only: c.sms_only === true, revoked: c.revoked === true,
    has_app: !!(member?.token && verified(member, now)),
  };
}

export async function revoke(store: Store, id: string, contactId: string, now: number) {
  const contact = await store.update(id, i => {
    const c = i.contacts.find(c => c.id === contactId);
    if (!c) fail(404, "not_found");
    if (c.status !== "declined" && c.status !== "opted_out") endRole(c, "invalid");
    c.revoked = true;
    return c;
  });
  return contactView(store, contact, now);
}

export async function otp(store: Store, sms: SmsProvider, id: string, phone: unknown, now: number) {
  if (!isValidPhone(phone)) fail(400, "invalid_phone");
  const code = String(randomInt(100000, 1000000));
  await store.update(id, i => {
    i.otp = { phone, digest: digest(id + code), expires: now + 300000, attempts: 0 };
  });
  // No provider, no code: never let the app wait for a text that cannot come.
  if (await sms.send(randomUUID(), phone, `Sahi verification code ${code}`) === false) fail(503, "sms_unavailable");
}

export async function verify(store: Store, id: string, phone: unknown, code: unknown, now: number) {
  const secret = randomBytes(32).toString("base64url");
  const until = await store.update(id, i => {
    const challenge = i.otp;
    if (!challenge || challenge.expires <= now || ++challenge.attempts > 5 ||
      challenge.phone !== phone || typeof code !== "string" || !matches(id + code, challenge.digest)
      || (i.verified && i.verified !== phone)) return;
    delete i.otp;
    i.verified = challenge.phone;
    i.contactHash = digest(secret);
    i.until = now + 30 * DAY;
    return i.until;
  });
  if (!until) fail(401, "unauthorized");
  return { token: id + "." + secret, expires_at: new Date(until).toISOString() };
}

export function verified(i: Install, now: number) {
  return !!i.verified && (i.until ?? 0) > now;
}

export async function answerInvite(store: Store, member: Install, code: string, decline: boolean, now: number) {
  if (!verified(member, now)) fail(401, "unauthorized");
  const hash = digest(code.length === 10 ? code.toUpperCase() : code);
  const driver = await store.invited(hash);
  if (!driver) fail(404, "not_found");
  return store.update(driver, i => {
    const c = i.contacts.find(c => c.invite === hash);
    if (!c || c.phone !== member.verified) fail(404, "not_found");
    if (c.expires <= now || c.status !== "invited" || (!decline && (c.active === false || c.sms_only))) fail(410, "invite_expired");
    if (decline) {
      endRole(c, "declined");
      return { status: c.status };
    }
    c.status = "accepted";
    c.member = member.id;
    return { driver_id: i.id, driver_name: i.driver, status: c.status };
  });
}

export async function contactDriver(store: Store, viewer: Install, e: Emergency, now: number) {
  if (!verified(viewer, now)) return;
  const driver = await store.install(e.owner);
  if (driver?.contacts.some(c => appAccess(c) && c.member === viewer.id &&
    e.recipients.some(r => r.contact_id === c.id && r.member === viewer.id))) return driver;
}
