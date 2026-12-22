// AC-SOS-6. Keep these templates in sync with app/src/services/sos-message.ts.
export type SosMessageKind = 'crash' | 'manual' | 'unresponsive';
export type SosMessageFix = { lat: number; lon: number; at: number } | null | undefined;

const LIMIT = 160;
const STALE_MS = 120_000;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WHAT = { crash: 'may have crashed', manual: 'asked for help', unresponsive: 'is not responding' };

const format = new Intl.DateTimeFormat('en-GB', {
  timeZone: process.env.SOS_TIME_ZONE ?? 'Africa/Cairo', timeZoneName: 'shortOffset',
  year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

function parts(ms: number) {
  return Object.fromEntries(format.formatToParts(ms).map(part => [part.type, part.value]));
}

function timeOf(ms: number) {
  const { hour, minute, timeZoneName } = parts(ms);
  const zone = format.resolvedOptions().timeZone === 'Africa/Cairo'
    ? timeZoneName === 'GMT+3' ? 'EEST' : 'EET' : timeZoneName;
  return `${hour}:${minute} ${zone}`;
}

function dateOf(ms: number) {
  const { day, month, year } = parts(ms);
  return `${day} ${MONTHS[Number(month) - 1]} ${year}`;
}

const valid = (fix: SosMessageFix) =>
  fix && Math.abs(fix.lat) <= 90 && Math.abs(fix.lon) <= 180 ? fix : null;
const place = (fix: { lat: number; lon: number }) => `${fix.lat.toFixed(5)},${fix.lon.toFixed(5)}`;

/** Printable GSM-7 only, shortened so the whole text stays one message. */
function fitted(name: string | undefined, render: (who: string) => string): string {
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
