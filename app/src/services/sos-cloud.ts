// FR-SOS-4/6/9, FR-CON-4: the cloud second path. The phone's own SMS is primary and
// lives in the native engine; this only runs while the app process is alive.
//
// The v2 API takes `channels` once per emergency (a repeated client_id sends nothing
// new), so the choice is made once: app alerts alone as soon as every contact's phone
// SMS is confirmed; SMS as well as soon as one definitely failed, or when one is still
// unconfirmed CLOUD_SMS_LIMIT_MS after dispatch.
import { AppState } from 'react-native';
import { create } from 'zustand';
import type { SosContact, SosFix, SosSnapshot } from '@modules/sahi-native';

import type { Delivery } from '@/components/delivery-row';
import { useSecure } from '@/state/secure';
import { useSettings } from '@/state/settings';
import { kv } from '@/state/storage';

import { relay, type SosClient } from './relay/client';
import type { AckKind, CloudChannel, CloudDelivery, CloudEmergency, CloudState } from './relay/types';
import { snapshots, watchSos } from './sos-controller';

export const CLOUD_SMS_LIMIT_MS = 60_000;
/** Same window as the engine's overdue rule: after it, an unsent SOS is not sent. */
const GIVE_UP_MS = 30 * 60_000;
const KEEP_MS = 24 * 60 * 60_000;
const EVERY_MS = 5_000;
const KEY = 'sahi.sos-cloud';

export type CloudJob = {
  uuid: string;
  kind: SosSnapshot['kind'];
  at: number;
  /** Dropped as soon as the service has it. */
  location: SosFix | null;
  channels: CloudChannel[] | null;
  state: 'waiting' | 'posted' | 'failed' | 'skipped';
  retract: 'no' | 'wanted' | 'done';
  checkedAt: number;
  status: CloudEmergency | null;
};

function load(): CloudJob[] {
  try {
    const saved: unknown = JSON.parse((kv.getItem(KEY) as string | null) ?? '[]');
    return Array.isArray(saved) ? saved as CloudJob[] : [];
  } catch {
    return [];
  }
}

export const useCloud = create<{ jobs: CloudJob[] }>(() => ({ jobs: [] }));
let loaded = false;
function jobs(): CloudJob[] {
  if (!loaded) {
    loaded = true;
    useCloud.setState({ jobs: load() });
  }
  return useCloud.getState().jobs;
}
function save(next: CloudJob[]) {
  void kv.setItem(KEY, JSON.stringify(next));
  useCloud.setState({ jobs: next });
}
const put = (job: CloudJob) => save(jobs().map((j) => j.uuid === job.uuid ? job : j));

export function resetCloudJobs() {
  save([]);
  loaded = false;
}

const phoneOk = (c: SosContact) => !!c.confirmed || c.state === 'SENT' || c.state === 'DELIVERED';

/** Null = not yet decided. */
export function cloudChannels(row: Pick<SosSnapshot, 'contacts' | 'dispatchedAt'>, now: number): CloudChannel[] | null {
  if (row.contacts.every(phoneOk)) return ['push'];
  const settled = row.contacts.every((c) => c.state !== 'QUEUED' && c.state !== 'SUBMITTING');
  if (settled && row.contacts.some((c) => c.state === 'FAILED' && !c.confirmed)) return ['sms', 'push'];
  return now - (row.dispatchedAt ?? now) >= CLOUD_SMS_LIMIT_MS ? ['sms', 'push'] : null;
}

let running = false;
export async function syncCloud(now = Date.now(), client: SosClient = relay): Promise<void> {
  if (running || !client.configured()) return;
  running = true;
  try {
    const rows = snapshots();
    const known = jobs();
    const added: CloudJob[] = rows
      .filter((r) => !r.demo && !r.cleared && r.stage === 'DISPATCHED' && r.contacts.length > 0 &&
        now - (r.dispatchedAt ?? 0) < GIVE_UP_MS && !known.some((j) => j.uuid === r.uuid))
      .map((r) => ({ uuid: r.uuid, kind: r.kind, at: r.trigger, location: r.location ?? null, channels: null,
        state: 'waiting', retract: 'no', checkedAt: 0, status: null }));
    const kept = known.filter((j) => now - j.at < KEEP_MS);
    if (added.length || kept.length !== known.length) save([...kept, ...added]);
    for (const job of jobs()) {
      try {
        await step(job, rows.find((r) => r.uuid === job.uuid), now, client);
      } catch {
        // The job stays as saved and is tried again.
      }
    }
  } finally {
    running = false;
  }
}

async function step(saved: CloudJob, row: SosSnapshot | undefined, now: number, client: SosClient) {
  let job = saved;
  const update = (patch: Partial<CloudJob>) => { job = { ...job, ...patch }; put(job); };
  if (row?.cleared && job.retract === 'no') {
    // `channels` is set once a request may have reached the service.
    update(job.channels ? { retract: 'wanted', checkedAt: 0 } : { state: 'skipped', retract: 'done', location: null });
  }
  if (job.state === 'failed' || job.state === 'skipped' || now - job.checkedAt < EVERY_MS) return;

  if (job.retract === 'wanted') {
    update({ checkedAt: now });
    const res = await client.retract(job.uuid);
    if (res?.emergency) update({ retract: 'done', state: 'posted', status: res.emergency, location: null });
    else if (res?.status === 404) update({ retract: 'done', state: 'skipped', location: null });
    return;
  }

  if (job.state === 'waiting') {
    if (now - job.at >= GIVE_UP_MS) return update({ state: 'failed', location: null });
    const channels = job.channels ?? (row ? cloudChannels(row, now) : ['sms', 'push'] satisfies CloudChannel[]);
    if (!channels) return;
    update({ channels, checkedAt: now });
    const fix = job.location;
    const res = await client.create({ client_id: job.uuid, kind: job.kind, t_event: job.at, channels,
      location: fix && { lat: fix.lat, lon: fix.lon, fix_at: Math.round(fix.at),
        ...(typeof fix.accuracy === 'number' && fix.accuracy >= 0 ? { accuracy_m: fix.accuracy } : {}) } });
    if (res?.emergency) update({ state: 'posted', status: res.emergency, location: null });
    else if (res?.status === 400) update({ state: 'failed', location: null });
    else if (res?.status === 422) {
      // The service has no contacts for this install yet.
      await client.syncContacts(useSettings.getState().driverName ?? 'Driver', row?.contacts ?? useSecure.getState().contacts);
    }
    return;
  }

  if (now - job.at < GIVE_UP_MS) {
    update({ checkedAt: now });
    const res = await client.get(job.uuid);
    if (res?.emergency) update({ status: res.emergency });
  }
}

/** No timer and no work in a build without the cloud service. */
export function startCloudSos(client: SosClient = relay): () => void {
  jobs();
  const run = () => { void syncCloud(Date.now(), client).catch(() => {}); };
  if (!client.configured()) return () => {};
  run();
  const timer = setInterval(run, EVERY_MS);
  const stop = watchSos(run);
  const sub = AppState.addEventListener('change', run);
  return () => { clearInterval(timer); stop(); sub.remove(); };
}

const CLOUD: Record<CloudState, Delivery['state']> = {
  not_applicable: 'NOT_NEEDED', queued: 'QUEUED', sent: 'SENT', delivered: 'DELIVERED',
  failed: 'FAILED', undeliverable: 'FAILED', unknown: 'UNKNOWN',
};

/** The service only knows the last four digits; two contacts sharing them stay unknown. */
function remote(job: CloudJob | undefined, contact: SosContact, all: SosContact[]): CloudDelivery | undefined {
  const last4 = contact.phone.slice(-4);
  if (all.filter((c) => c.phone.slice(-4) === last4).length > 1) return undefined;
  const found = job?.status?.contacts.filter((c) => c.phone_last4 === last4) ?? [];
  return found.length === 1 ? found[0] : undefined;
}

function phoneState(row: Pick<SosSnapshot, 'cleared'>, c: SosContact): Delivery['state'] {
  if (row.cleared && c.tried === false) return 'NOT_NEEDED';
  return c.noSignal ? 'QUEUED' : c.state;
}

/** C2 rows for one contact. Without the cloud service only the phone's own SMS is shown. */
export function contactDelivery({ row, contact, job, cloud, optedOut }: {
  row: SosSnapshot; contact: SosContact; job?: CloudJob; cloud: boolean; optedOut: boolean;
}): Delivery[] {
  const phone: Delivery = { channel: 'phone', state: phoneState(row, contact) };
  if (!cloud) return [phone];
  const server = remote(job, contact, row.contacts);
  let sms: Delivery['state'];
  let push: Delivery['state'];
  if (!job) {
    sms = row.cleared || phoneOk(contact) ? 'NOT_NEEDED' : 'WAITING';
    push = row.cleared ? 'NOT_NEEDED' : 'QUEUED';
  } else if (job.state === 'skipped') {
    sms = push = 'NOT_NEEDED';
  } else if (job.state === 'failed') {
    sms = phoneOk(contact) ? 'NOT_NEEDED' : 'FAILED';
    push = 'FAILED';
  } else if (job.state === 'waiting') {
    sms = phoneOk(contact) ? 'NOT_NEEDED' : job.channels?.includes('sms') ? 'QUEUED' : 'WAITING';
    push = 'QUEUED';
  } else {
    sms = !job.channels?.includes('sms') && job.channels ? (phoneOk(contact) ? 'NOT_NEEDED' : 'UNKNOWN')
      : server ? CLOUD[server.sms] : 'UNKNOWN';
    push = !server ? 'UNKNOWN' : server.push === 'not_applicable' ? 'NOT_ENROLLED'
      : server.push === 'delivered' ? 'SENT' : CLOUD[server.push];
  }
  return [phone, { channel: 'cloud', state: sms }, { channel: 'push', state: optedOut ? 'OPTED_OUT' : push }];
}

/** A person acted: never part of any delivery state. The strongest reply wins. */
export function acknowledgement(job: CloudJob | undefined, contact: SosContact, all: SosContact[]) {
  const acks = remote(job, contact, all)?.acknowledgements ?? [];
  const strength: AckKind[] = ['called_driver', 'on_my_way', 'seen'];
  for (const kind of strength) {
    const found = acks.find((a) => a.kind === kind);
    if (found) return found;
  }
  return null;
}
