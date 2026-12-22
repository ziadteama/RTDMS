import { DAY, type Store, type Job, type State, type Emergency } from "../store/Store.ts";
import { ChannelError, pushPayload, type SmsProvider, type PushSender } from "../transport/channels.ts";
import { contactDriver } from "./contacts.ts";
import { buildAllClearSms, buildSosSms } from "./sosMessage.ts";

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
    const e = j.retract ? await this.store.get(j.event) : await this.store.edit(j.event, event => {
      const recipient = event.recipients.find(r => r.contact_id === j.target);
      if (recipient && event.status === "active") {
        if (j.channel === "sms" && (recipient.phone_sms === "sent" || recipient.phone_sms === "delivered")) {
          recipient.sms.state = "not_applicable";
        } else {
          recipient[j.channel].state = "unknown";
          if (j.channel === "sms") recipient.smsUncertain = true;
          else recipient.pushUncertain = true;
        }
      }
      return {};
    });
    const r = e?.recipients.find(r => r.contact_id === j.target);
    if (!e || !r || e.status !== (j.retract ? "retracted" : "active")) return "not_applicable";
    if (j.channel === "push") return this.sendPush(j, e, r.member);
    if (!j.retract && r.sms.state === "not_applicable") return "not_applicable";
    const loc = this.clock() < e.created + DAY ? e.location : null;
    const facts = {
      name: e.driver_name, trigger: e.t_event, now: j.retract ? e.retractedAt ?? j.due : e.created,
      fix: loc ? { ...loc, at: loc.fix_at ?? e.t_event } : null,
    };
    const sent = await this.sms.send(j.id, r.phone, j.retract ? buildAllClearSms(facts) : buildSosSms({ ...facts, kind: e.kind }));
    if (sent === false) return "failed";
    return "sent";
  }

  private async sendPush(j: Job, e: Emergency, memberId: string | undefined): Promise<State> {
    const member = memberId ? await this.store.install(memberId) : undefined;
    const token = member?.token;
    if (!member || !token || !await contactDriver(this.store, member, e, this.clock())) return "not_applicable";
    try {
      const sent = await this.push.send(j.id, token, pushPayload(e.client_id, j.retract), async () => {
        const current = await this.store.install(member.id);
        if (current?.token !== token || !await contactDriver(this.store, current, e, this.clock())) return false;
        const latest = await this.store.get(j.event);
        return latest?.status === (j.retract ? "retracted" : "active");
      });
      if (sent === false) return "failed";
    } catch (error) {
      if (!(error instanceof ChannelError)) throw error;
      if (error.outcome === "suppressed") return "not_applicable";
      if (error.outcome !== "unregistered") throw error;
      await this.store.update(member.id, install => {
        if (install.token === token) delete install.token;
      }).catch(async error => {
        if (await this.store.install(member.id)) throw error;
      });
      return "undeliverable";
    }
    return "sent";
  }

  async runOnce() {
    const j = await this.store.claim(this.clock());
    if (!j) return false;
    let state: State;
    try {
      state = j.attempts > 5 ? "unknown" : await this.send(j);
    } catch (error) {
      state = j.attempts < 5 && (!(error instanceof ChannelError) || error.outcome === "retry") ? "queued" : "failed";
    }
    await this.store.edit(j.event, e => {
      const r = e.recipients.find(r => r.contact_id === j.target)!;
      if (!j.retract) {
        r[j.channel].state = state;
        if (j.attempts === 1 && (state === "failed" || state === "not_applicable" || state === "undeliverable")) {
          if (j.channel === "sms") r.smsUncertain = false;
          else r.pushUncertain = false;
        }
      }
      const due = this.clock() + 1000 * 2 ** (j.attempts - 1);
      return { finish: j, add: state === "queued" ? [{ ...j, due }] : [] };
    });
    return true;
  }
}
