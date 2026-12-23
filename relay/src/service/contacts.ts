import { randomBytes, randomInt, randomUUID } from "node:crypto";
import { DAY, type Store, type Install, type Emergency, type Contact } from "../store/Store.ts";
import { validateRegisterPayload, isValidPhone } from "../domain/validate.ts";
import type { SmsProvider } from "../transport/channels.ts";
import { digest, matches } from "../http/auth.ts";
import { appAccess, endRole } from "./relationships.ts";
import { fail } from "../http/problem.ts";

// An invitation-verified phone stays verified: a contact who never opens the app must still get alerts.
const VERIFIED_FOR = 36500 * DAY;
const ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ";

/** A fresh single-use code; only its digest is kept, so any older code stops working. */
function issue(c: Contact, now: number) {
  // 32^10 = 2^50 possibilities. Over seven days: 70 tries per install and
  // 140 per IP, at most 140 / 2^50 (~1.25e-13) per IP for one invitation.
  const code = Array.from(randomBytes(10), byte => ALPHABET[byte & 31]).join("");
  c.invite = digest(code);
  c.expires = now + 7 * DAY;
  return code;
}

async function invitationView(store: Store, c: Contact, code: string | undefined, now: number) {
  return { ...await contactView(store, c, now), ...(code ? { invite_code: code, invite_expires_at: new Date(c.expires).toISOString() } : {}) };
}

export async function replace(store: Store, id: string, body: unknown, now: number) {
  const parsed = validateRegisterPayload(body);
  if (!parsed.ok) fail(400, parsed.error);
  const { driverName, driverPhone, contacts } = parsed.data;
  const codes = new Map<string, string>();
  const current = await store.update(id, i => {
    i.driver = driverName;
    if (driverPhone === null) delete i.driverPhone;
    else if (driverPhone !== undefined) i.driverPhone = driverPhone;
    const previous = [...i.contacts, ...i.archived ?? []];
    i.contacts = contacts.map(c => {
      const old = previous.find(item => item.phone === c.phone);
      const next: Contact = old ? { ...old, ...c } : { ...c, id: randomUUID(), status: "invited", invite: "", expires: 0 };
      if (next.status === "invited" && !next.invite && next.active !== false && !next.sms_only) codes.set(next.id, issue(next, now));
      return next;
    });
    i.archived = previous.filter(c => c.status !== "invited" && !contacts.some(next => next.phone === c.phone));
    return i.contacts;
  });
  return { contacts: await Promise.all(current.map(c => invitationView(store, c, codes.get(c.id), now))) };
}

/** The driver's explicit "invite again": the only way back for someone who declined, opted out or was revoked. */
export async function reinvite(store: Store, id: string, contactId: string, now: number) {
  const { contact, code } = await store.update(id, i => {
    const c = i.contacts.find(c => c.id === contactId);
    if (!c) fail(404, "not_found");
    if (c.status === "accepted") fail(409, "already_accepted");
    if (c.active === false || c.sms_only) fail(409, "contact_not_eligible");
    c.status = "invited";
    delete c.member;
    delete c.revoked;
    return { contact: c, code: issue(c, now) };
  });
  return invitationView(store, contact, code, now);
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
    i.until = Math.max(i.until ?? 0, now + 30 * DAY);
    return i.until;
  });
  if (!until) fail(401, "unauthorized");
  return { token: id + "." + secret, expires_at: new Date(until).toISOString() };
}

export function verified(i: Install, now: number) {
  return !!i.verified && (i.until ?? 0) > now;
}

/** Holding the code texted to a number is the proof of that number; no separate phone code. */
// `held` is the contact token the caller signed with: it is kept, so a lost reply cannot strand them.
export async function answerInvite(store: Store, memberId: string, code: string, decline: boolean, now: number, held?: string) {
  const hash = digest(code.length === 10 ? code.toUpperCase() : code);
  const driver = await store.invited(hash);
  if (!driver) fail(404, "not_found");
  const open = (i: Install | undefined) => {
    const c = i?.contacts.find(c => c.invite === hash);
    if (!c) fail(404, "not_found");
    // The same install may ask again when the reply with its token was lost.
    const retry = !decline && !held && c.status === "accepted" && c.member === memberId;
    if (c.expires <= now || (c.status !== "invited" && !retry) || (!decline && (c.active === false || c.sms_only))) fail(410, "invite_expired");
    return c;
  };
  const { phone } = open(await store.install(driver));
  const sameNumber = (member: Install | undefined) => {
    if (member?.verified && member.verified !== phone) fail(409, "phone_mismatch");
  };
  sameNumber(await store.install(memberId));
  // The invitation is used up first, so two requests can never both win it.
  const answer = await store.update(driver, i => {
    const c = open(i);
    if (decline) endRole(c, "declined");
    else {
      c.status = "accepted";
      c.member = memberId;
    }
    return { driver_id: i.id, driver_name: i.driver, status: c.status };
  });
  if (decline) return { status: answer.status };
  const secret = randomBytes(32).toString("base64url");
  const until = now + VERIFIED_FOR;
  await store.update(memberId, member => {
    sameNumber(member);
    member.verified = phone;
    if (!held) member.contactHash = digest(secret);
    member.until = until;
  });
  return { token: held ?? memberId + "." + secret, expires_at: new Date(until).toISOString(), ...answer };
}

export async function contactDriver(store: Store, viewer: Install, e: Emergency, now: number) {
  if (!verified(viewer, now)) return;
  const driver = await store.install(e.owner);
  if (driver?.contacts.some(c => appAccess(c) && c.member === viewer.id &&
    e.recipients.some(r => r.contact_id === c.id && r.member === viewer.id))) return driver;
}
