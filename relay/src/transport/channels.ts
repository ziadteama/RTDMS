export function pushPayload(client_id: string, retract = false) {
  return { client_id, title: retract ? "Sahi alert retracted" : "Sahi emergency alert" };
}

export interface SmsProvider {
  send(key: string, phone: string, text: string): Promise<void | false>;
}
export interface PushSender {
  send(key: string, token: string, payload: ReturnType<typeof pushPayload>, stillAllowed?: () => Promise<boolean>): Promise<void | false>;
}

class Fake<T> {
  private readonly capture: boolean;
  constructor(capture = true) { this.capture = capture; }
  readonly sent = new Map<string, T>();
  failures = 0;
  protected async record(key: string, value: T): Promise<void | false> {
    if (this.sent.has(key)) return;
    if (this.failures > 0) {
      this.failures--;
      throw new Error("temporary failure");
    }
    if (!this.capture) return false as const;
    this.sent.set(key, value);
  }
}

export class FakeSmsProvider extends Fake<{ phone: string; text: string }> implements SmsProvider {
  send(key: string, phone: string, text: string) { return this.record(key, { phone, text }); }
}
export class FakePushSender extends Fake<{ token: string; payload: ReturnType<typeof pushPayload> }> implements PushSender {
  send(key: string, token: string, payload: ReturnType<typeof pushPayload>) {
    return this.record(key, { token, payload });
  }
}

export class ChannelError extends Error {
  readonly outcome: "retry" | "failed" | "unregistered" | "suppressed";
  constructor(outcome: ChannelError["outcome"]) {
    super(outcome);
    this.outcome = outcome;
  }
}
