export type Clock = () => number;

export interface LimiterCheckResult {
  allowed: boolean;
  retryAfterSec?: number;
}

export interface RateLimiter {
  check(key: string, limit: number, windowMs: number): LimiterCheckResult;
}

export class SlidingWindowLimiter implements RateLimiter {
  private readonly records = new Map<string, number[]>();
  private nextSweep = 0;
  private longestWindow = 0;
  private readonly clock: Clock;

  constructor(clock: Clock = Date.now) {
    this.clock = clock;
  }

  check(key: string, limit: number, windowMs: number): LimiterCheckResult {
    const now = this.clock();
    this.longestWindow = Math.max(windowMs, this.longestWindow);
    if (now >= this.nextSweep) {
      for (const [id, times] of this.records) {
        if (times.at(-1)! <= now - this.longestWindow) this.records.delete(id);
      }
      this.nextSweep = now + 60000;
    }
    const threshold = now - windowMs;

    const existing = this.records.get(key) ?? [];
    const valid = existing.filter((ts) => ts > threshold);

    if (valid.length >= limit) {
      const oldest = valid[0] ?? now;
      const retryAfterMs = oldest + windowMs - now;
      const retryAfterSec = Math.max(1, Math.ceil(retryAfterMs / 1000));
      this.records.set(key, valid);
      return { allowed: false, retryAfterSec };
    }

    valid.push(now);
    this.records.set(key, valid);
    return { allowed: true };
  }
}

export const INVITE_WINDOW = 86400000;

export function inviteBudget(install: number[], ip: number[], now: number) {
  const recent = (times: number[]) => times.filter(time => time > now - INVITE_WINDOW).sort((a, b) => a - b);
  const perInstall = recent(install);
  const perIp = recent(ip);
  const blockedUntil = Math.max(perInstall.length >= 10 ? perInstall[0]! + INVITE_WINDOW : 0,
    perIp.length >= 20 ? perIp[0]! + INVITE_WINDOW : 0);
  if (blockedUntil > now) return { retry: Math.ceil((blockedUntil - now) / 1000) };
  return { perInstall: [...perInstall, now], perIp: [...perIp, now] };
}
