// C6, FR-SOS-4/6. Only the non-Android fallback composes from this; Android uses the same
// rules in SosEngine.kt, and both are tested against the same strings.
export type SosMessageKind = 'crash' | 'manual' | 'unresponsive';
export type SosMessageFix = { lat: number; lon: number; at: number } | null | undefined;

const LIMIT = 160;
const STALE_MS = 120_000;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WHAT = { crash: 'may have crashed', manual: 'asked for help', unresponsive: 'is not responding' };
const two = (n: number) => String(n).padStart(2, '0');

function zoneName(at: Date): string {
  const minutes = -at.getTimezoneOffset();
  if (Intl.DateTimeFormat().resolvedOptions().timeZone === 'Africa/Cairo') return minutes === 180 ? 'EEST' : 'EET';
  if (minutes === 0) return 'GMT';
  const rest = Math.abs(minutes) % 60;
  return `GMT${minutes < 0 ? '-' : '+'}${Math.floor(Math.abs(minutes) / 60)}${rest ? `:${two(rest)}` : ''}`;
}
const timeOf = (ms: number) => {
  const d = new Date(ms);
  return `${two(d.getHours())}:${two(d.getMinutes())} ${zoneName(d)}`;
};
const dateOf = (ms: number) => {
  const d = new Date(ms);
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
};

const valid = (fix: SosMessageFix) =>
  fix && Math.abs(fix.lat) <= 90 && Math.abs(fix.lon) <= 180 ? fix : null;
const place = (fix: { lat: number; lon: number }) => `${fix.lat.toFixed(5)},${fix.lon.toFixed(5)}`;

/** Printable GSM-7 only, with the name shortened so the whole text stays one message. */
export function fitted(name: string | undefined, render: (who: string) => string): string {
  const plain = (name ?? '').normalize('NFD').replace(/\p{M}+/gu, '').replace(/[^A-Za-z0-9 .'-]/g, '')
    .replace(/ +/g, ' ').trim();
  const who = !plain || plain === 'Driver' ? 'The driver' : plain;
  return render(who.slice(0, Math.max(0, LIMIT - render('').length)).trim());
}

export function buildSosSms({ kind, name, trigger, now, fix }: {
  kind: SosMessageKind; name?: string; trigger: number; now: number; fix?: SosMessageFix;
}): string {
  const at = `${timeOf(trigger)}, ${dateOf(trigger)}`;
  const here = valid(fix);
  return fitted(name, (who) => {
    const start = `Sahi SOS: ${who} ${WHAT[kind]}`;
    if (!here) return `${start} at ${at}. Location unknown. Please call now.`;
    const age = now - here.at;
    if (age >= 0 && age <= STALE_MS) return `${start}. Location ${place(here)} at ${at}. Please call now.`;
    const minutes = Math.floor(age / 60_000);
    const old = age < 0 ? 'age unknown' : minutes > 999 ? '999+ min old' : `${minutes} min old`;
    return `${start} at ${at}. Last location ${place(here)} at ${timeOf(here.at)} (${old}). Please call now.`;
  });
}

export function buildAllClearSms({ name, now, trigger, fix }: {
  name?: string; now: number; trigger: number; fix?: SosMessageFix;
}): string {
  const here = valid(fix);
  return fitted(name, (who) => {
    const start = `Sahi: ${who} is OK, sent at ${timeOf(now)}, ${dateOf(now)}.`;
    if (!here) return `${start} SOS at ${timeOf(trigger)}, location unknown.`;
    return `${start} SOS location was ${place(here)} at ${timeOf(trigger - here.at > STALE_MS ? here.at : trigger)}.`;
  });
}
