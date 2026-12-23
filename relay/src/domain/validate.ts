import type { Input } from "../store/Store.ts";

const E164_REGEX = /^\+[1-9]\d{6,14}$/;
const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export interface ValidContact {
  name: string;
  phone: string;
  active?: boolean;
  sms_only?: boolean;
}

export interface ValidRegisterPayload {
  driverName: string;
  driverPhone?: string | null;
  contacts: ValidContact[];
}


export function isValidUuid(val: unknown): val is string {
  return typeof val === "string" && UUID_REGEX.test(val);
}

export function isValidPhone(val: unknown): val is string {
  return typeof val === "string" && E164_REGEX.test(val);
}

export function isValidName(val: unknown): val is string {
  if (typeof val !== "string") return false;
  const trimmed = val.trim();
  return trimmed.length >= 1 && [...val].length <= 60;
}

export function isValidKind(val: unknown): val is "crash" | "manual" | "unresponsive" {
  return val === "crash" || val === "manual" || val === "unresponsive";
}

export function validateCoordinates(
  lat: unknown,
  lon: unknown,
): { lat: number | null; lon: number | null } | null {
  if (lat === null && lon === null) {
    return { lat: null, lon: null };
  }
  if (typeof lat !== "number" || typeof lon !== "number") {
    return null;
  }
  if (Number.isNaN(lat) || Number.isNaN(lon)) {
    return null;
  }
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) {
    return null;
  }
  return { lat, lon };
}

function parseAndDeduplicateContacts(
  rawList: unknown,
): { contacts: ValidContact[] } | { error: string } {
  if (!Array.isArray(rawList)) {
    return { error: "invalid_contacts" };
  }
  if (rawList.length > 5) return { error: "contacts_limit" };
  const seenPhones = new Set<string>();
  const contacts: ValidContact[] = [];

  for (const item of rawList) {
    if (!item || typeof item !== "object") {
      return { error: "invalid_contact" };
    }
    const c = item as Record<string, unknown>;
    if (!isValidName(c["name"])) {
      return { error: "invalid_contact_name" };
    }
    if (!isValidPhone(c["phone"])) {
      return { error: "invalid_phone" };
    }
    for (const flag of [c.active, c.sms_only]) {
      if (flag !== undefined && typeof flag !== "boolean") return { error: "invalid_contact_flags" };
    }
    const phone = (c["phone"] as string).trim();
    if (!seenPhones.has(phone)) {
      seenPhones.add(phone);
      contacts.push({ name: (c["name"] as string).trim(), phone,
        ...(typeof c.active === "boolean" ? { active: c.active } : {}),
        ...(typeof c.sms_only === "boolean" ? { sms_only: c.sms_only } : {}) });
    }
  }

  return { contacts };
}

export function validateRegisterPayload(
  body: unknown,
): { ok: true; data: ValidRegisterPayload } | { ok: false; error: string } {
  if (!body || typeof body !== "object") {
    return { ok: false, error: "invalid_body" };
  }
  const b = body as Record<string, unknown>;
  if (!isValidName(b["driver_name"])) {
    return { ok: false, error: "invalid_driver_name" };
  }

  const driverPhone = b.driver_phone;
  if (driverPhone != null && !isValidPhone(driverPhone)) return { ok: false, error: "invalid_driver_phone" };
  const parsed = parseAndDeduplicateContacts(b["contacts"]);
  if ("error" in parsed) {
    return { ok: false, error: parsed.error };
  }

  return {
    ok: true,
    data: {
      driverName: (b["driver_name"] as string).trim(),
      contacts: parsed.contacts,
      driverPhone,
    },
  };
}


export function emergency(b: Record<string, unknown>): Input | undefined {
  if (!isValidUuid(b.client_id) || !isValidKind(b.kind) || !timestamp(b.t_event)) return;
  const channels = b.channels === undefined ? ["sms", "push"] : b.channels;
  if (!Array.isArray(channels) || channels.some(c => c !== "sms" && c !== "push")
    || new Set(channels).size !== channels.length) return;
  const location = parseLocation(b.location);
  if (location === undefined) return;
  return { client_id: b.client_id.toLowerCase(), kind: b.kind, t_event: b.t_event, channels, location };
}

function timestamp(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && Math.abs(value) <= 8.64e15;
}

export function parseLocation(value: unknown): Input["location"] | undefined {
  if (value == null) return null;
  if (typeof value === "object") {
    const { lat, lon, accuracy_m, fix_at } = value as NonNullable<Input["location"]>;
    if (typeof lat !== "number" || typeof lon !== "number" || !validateCoordinates(lat, lon)) return;
    if (accuracy_m !== undefined && (!Number.isFinite(accuracy_m) || accuracy_m < 0)) return;
    if (fix_at !== undefined && !timestamp(fix_at)) return;
    return { lat, lon, accuracy_m, fix_at };
  }
}
