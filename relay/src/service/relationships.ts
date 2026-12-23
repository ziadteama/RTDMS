import type { Contact, Install } from "../store/Store.ts";

export function appAccess(c: Contact) {
  return c.status === "accepted" && c.active !== false && !c.sms_only && !!c.member;
}

export function endRole(c: Contact, status: "declined" | "opted_out" | "invalid") {
  c.status = status;
  delete c.member;
}

/** Ends what is linked to this install only: whoever saw an invite code cannot opt the number out elsewhere. */
export function optOutInProfile(i: Install, id: string) {
  let found = false;
  for (const c of [...i.contacts, ...i.archived ?? []]) {
    if (c.member !== id) continue;
    endRole(c, "opted_out");
    found = true;
  }
  return found;
}

export function unlinkInstall(i: Install, id: string) {
  for (const c of [...i.contacts, ...i.archived ?? []]) {
    if (c.member !== id) continue;
    endRole(c, "invalid");
    c.revoked = true;
  }
}
