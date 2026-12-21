import { DAY, type Store, type Job, type State } from "../store/Store.ts";
import { pushPayload, type SmsProvider, type PushSender } from "../transport/channels.ts";

export class OutboxWorker {
  private readonly store: Store;
  private readonly sms: SmsProvider;
  private readonly push: PushSender;
  private readonly clock: () => number;

  constructor(store: Store, sms: SmsProvider, push: PushSender, clock = Date.now) {
    this.store = store;
    this.sms = sms;
    this.push = push;
    this.clock = clock;
  }

  private async send(j: Job): Promise<State> {
    // Record an uncertain outcome before handing off to an external provider.
    // A concurrent retraction must include sends already in flight.
    const e = j.retract ? await this.store.get(j.event) : await this.store.edit(j.event, event => {
      const recipient = event.recipients.find(r => r.contact_id === j.target);
      if (recipient && event.status === "active") recipient[j.channel].state = "unknown";
      return {};
    });
    const r = e?.recipients.find(r => r.contact_id === j.target);
    if (!e || !r || e.status !== (j.retract ? "retracted" : "active")) return "not_applicable";
    if (j.channel === "push") {
      const token = r.member && (await this.store.install(r.member))?.token;
      if (!token) return "not_applicable";
      await this.push.send(j.id, token, pushPayload(e.client_id, j.retract));
    } else {
      const loc = this.clock() < e.created + DAY ? e.location : null;
      const text = j.retract ? `False alarm, ${e.driver_name} is OK`
        : `Sahi SOS: ${e.driver_name} needs help.${loc ? " " + loc.lat + "," + loc.lon : ""}`;
      await this.sms.send(j.id, r.phone, text);
    }
    return "sent";
  }

  async runOnce() {
    const j = await this.store.claim(this.clock());
    if (!j) return false;
    let state: State;
    try {
      state = await this.send(j);
    } catch {
      state = j.attempts < 5 ? "queued" : "failed";
    }
    await this.store.edit(j.event, e => {
      const r = e.recipients.find(r => r.contact_id === j.target)!;
      if (!j.retract) r[j.channel].state = state;
      const due = this.clock() + 1000 * 2 ** (j.attempts - 1);
      return { finish: j, add: state === "queued" ? [{ ...j, due }] : [] };
    });
    return true;
  }
}
