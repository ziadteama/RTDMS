import type { Acknowledgement, CloudContact, CloudDelivery, CloudEmergency } from './types';

// Bad or unfamiliar data is null, never a guess.
const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === 'string';
const oneOf = <T extends string>(v: unknown, values: readonly T[]): v is T => values.includes(v as T);

const STATES = ['not_applicable', 'queued', 'sent', 'delivered', 'failed', 'unknown', 'undeliverable'] as const;
const CONTACT = ['invited', 'accepted', 'declined', 'opted_out', 'invalid'] as const;
const ACKS = ['seen', 'on_my_way', 'called_driver'] as const;

export function parseContact(c: unknown): CloudContact | null {
  if (!isObj(c) || !isStr(c.id) || !isStr(c.name) || !isStr(c.phone_last4) || !oneOf(c.status, CONTACT)) return null;
  return {
    id: c.id, name: c.name, phone_last4: c.phone_last4, status: c.status, has_app: c.has_app === true,
    ...(isStr(c.invite_code) && isStr(c.invite_expires_at) ? { invite_code: c.invite_code, invite_expires_at: c.invite_expires_at } : {}),
  };
}

export function parseContacts(v: unknown): CloudContact[] | null {
  if (!isObj(v) || !Array.isArray(v.contacts)) return null;
  const out = v.contacts.map(parseContact);
  return out.every((c) => c !== null) ? (out as CloudContact[]) : null;
}

export function parseEmergency(v: unknown): CloudEmergency | null {
  if (!isObj(v) || !isStr(v.client_id) || !oneOf(v.status, ['active', 'resolved', 'retracted']) || !Array.isArray(v.contacts)) return null;
  const contacts: CloudDelivery[] = [];
  for (const c of v.contacts) {
    if (!isObj(c) || !isStr(c.contact_id) || !isStr(c.phone_last4) || !isObj(c.sms) || !isObj(c.push) ||
      !oneOf(c.sms.state, STATES) || !oneOf(c.push.state, STATES)) return null;
    const acknowledgements: Acknowledgement[] = [];
    for (const a of Array.isArray(c.acknowledgements) ? c.acknowledgements : []) {
      if (isObj(a) && oneOf(a.kind, ACKS) && isStr(a.at)) acknowledgements.push({ kind: a.kind, at: a.at });
    }
    contacts.push({ contact_id: c.contact_id, phone_last4: c.phone_last4, sms: c.sms.state, push: c.push.state, acknowledgements });
  }
  return { client_id: v.client_id, status: v.status, contacts };
}
