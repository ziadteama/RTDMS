import type { ValidContact } from "../domain/validate.ts";

export const DAY = 86400000;
export type Channel = "sms" | "push";
export type State = "not_applicable" | "queued" | "sent" | "delivered" | "failed" | "unknown" | "undeliverable";
export type Action = "seen" | "on_my_way" | "called_driver";
export interface Contact extends ValidContact {
  id: string;
  status: "invited" | "accepted" | "declined" | "opted_out" | "invalid";
  invite: string;
  expires: number;
  member?: string;
  revoked?: boolean;
}
export interface Install {
  id: string;
  hash: string;
  driver: string;
  contacts: Contact[];
  archived?: Contact[];
  driverPhone?: string;
  token?: string;
  otp?: { phone: string; digest: string; expires: number; attempts: number };
  verified?: string;
  until?: number;
  contactHash?: string;
}
export interface Input {
  client_id: string;
  kind: "crash" | "manual" | "unresponsive";
  t_event: number;
  channels: Channel[];
  location: { lat: number; lon: number; accuracy_m?: number; fix_at?: number } | null;
}
export type PhoneState = "not_applicable" | "sent" | "delivered" | "failed" | "unknown";

export interface Recipient {
  contact_id: string;
  phone: string;
  member?: string;
  sms: { state: State };
  smsUncertain?: boolean;
  phone_sms?: PhoneState;
  phone_all_clear?: PhoneState;
  push: { state: State };
  pushUncertain?: boolean;
  acknowledgements: { kind: Action; at: string }[];
}
export interface Emergency extends Input {
  owner: string;
  locationAdded?: boolean;
  retractedAt?: number;
  driver_name: string;
  created: number;
  status: "active" | "resolved" | "retracted";
  recipients: Recipient[];
}
export interface Job {
  id: string;
  event: string;
  target: string;
  channel: Channel;
  retract: boolean;
  due: number;
  attempts: number;
}

// Changes to an emergency and its jobs are committed together under a row lock.
export interface Changes {
  add?: Job[];
  cancel?: boolean;
  finish?: Job;
}
export interface Store {
  ready(): Promise<void>;
  register(install: Install): Promise<void>;
  remove(id: string): Promise<void>;
  install(id: string): Promise<Install | undefined>;
  invited(digest: string): Promise<string | undefined>;
  inviteAttempt(install: string, source: string, now: number): Promise<number | undefined>;
  optOut(member: string, driver?: string): Promise<boolean>;
  update<T>(id: string, edit: (install: Install) => T): Promise<T>;
  create(owner: string, id: string, build: (driver: Install) => { event: Emergency; jobs: Job[] }): Promise<{ event: Emergency; fresh: boolean }>;
  get(id: string): Promise<Emergency | undefined>;
  inbox(member: string, since: number): Promise<Emergency[]>;
  edit(id: string, change: (event: Emergency) => Changes): Promise<Emergency | undefined>;
  claim(now: number): Promise<Job | undefined>;
  purge(coords: number, metadata: number): Promise<void>;
}
