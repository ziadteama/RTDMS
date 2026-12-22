import { randomBytes, randomInt, randomUUID } from "node:crypto";
import { DAY, type Store, type Install, type Emergency, type Contact } from "../store/Store.ts";
import { validateRegisterPayload, isValidPhone } from "../domain/validate.ts";
import type { SmsProvider } from "../transport/channels.ts";
import { digest, matches } from "../http/auth.ts";
import { fail } from "../http/problem.ts";

export async function replace(store: Store, sms: SmsProvider, id: string, body: unknown, now: number) {
  const parsed = validateRegisterPayload(body);
  if (!parsed.ok) fail(400, parsed.error);
  const { driverName, contacts } = parsed.data;
  const invites: { phone: string; code: string }[] = [];
  const current = await store.update(id, i => {
    i.driver = driverName;
    i.contacts = contacts.map(c => {
      const previous = i.contacts.find(old => old.phone === c.phone);
      if (previous) return { ...previous, ...c };
      const code = randomBytes(24).toString("hex");
      invites.push({ phone: c.phone, code });
      return { ...c, id: randomUUID(), status: "invited", invite: digest(code), expires: now + 7 * DAY };
    });
    return i.contacts;
  });
  for (const { phone, code } of invites) {
    await sms.send(randomUUID(), phone, `${driverName} added you on Sahi. Reply STOP to opt out. Invite code ${code}`);
  }
  return {
    contacts: await Promise.all(current.map(async c => ({
      id: c.id, name: c.name, phone_last4: c.phone.slice(-4), status: c.status,
      has_app: !!(c.member && (await store.install(c.member))?.token),
    })))
  };
}

export async function otp(store: Store, sms: SmsProvider, id: string, phone: unknown, now: number) {
  if (!isValidPhone(phone)) fail(400, "invalid_phone");
  const code = String(randomInt(100000, 1000000));
  await store.update(id, i => {
    i.otp = { phone, digest: digest(id + code), expires: now + 300000, attempts: 0 };
  });
  await sms.send(randomUUID(), phone, `Sahi verification code ${code}`);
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

export async function accept(store: Store, member: Install, code: string, now: number) {
  if (!verified(member, now)) fail(401, "unauthorized");
  const hash = digest(code);
  const driver = await store.invited(hash);
  if (!driver) fail(404, "not_found");
  return store.update(driver, i => {
    const c = i.contacts.find(c => c.invite === hash);
    if (!c || c.phone !== member.verified) fail(404, "not_found");
    if (c.expires <= now || c.status !== "invited") fail(410, "invite_expired");
    c.status = "accepted";
    c.member = member.id;
    return { driver_name: i.driver, status: c.status };
  });
}

export async function canRead(store: Store, viewer: Install, e: Emergency, now: number) {
  if (viewer.id === e.owner) return true;
  if (!verified(viewer, now)) return false;
  const driver = await store.install(e.owner);
  return driver?.contacts.some((c: Contact) => c.member === viewer.id &&
    e.recipients.some(r => r.contact_id === c.id && r.member === viewer.id));
}
