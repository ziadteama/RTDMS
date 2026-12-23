// The Sahi app without a phone, for the simulator's phone panel (DemoPhone in phone.py).
//
//   node phone_demo.mjs --build <app folder>                        its web build -> sim/phone_app
//   node phone_demo.mjs <web build> <alert url> <status url> <width> <height>
//
// Serves the web build on a private local port, with /alert and /status passed on from the car's own
// sources, opens it in a hidden Chrome or Edge, and writes every new picture to stdout as a 4-byte
// length + PNG. stdin takes "down x y" / "up x y" (0..1 of the screen) and "gps lat lon km/h" (the
// car's, so the app knows it is driving); its end stops everything.
//
// Nothing can leave this computer: the web build never sends an SOS (app/src/services/emergency.ts),
// the contacts are made up, and the browser can only reach 127.0.0.1.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join, normalize, resolve } from 'node:path';
import { createInterface } from 'node:readline';

const REPO = join(import.meta.dirname, '../../..');

if (process.argv[2] === '--build') {
  const env = { ...process.env, CI: '1' };
  for (const k of Object.keys(env)) if (k.startsWith('EXPO_PUBLIC_')) delete env[k]; // no relay key in it
  const out = join(REPO, 'sim/phone_app');
  const app = resolve(process.argv[3]);
  const cli = join(app, 'node_modules/expo/bin/cli');
  if (!existsSync(cli)) throw new Error(`${app}: run \`npm ci\` there first`);
  if (!readFileSync(join(app, 'src/services/emergency.ts'), 'utf8').includes("getState().demo || process.env.EXPO_OS === 'web'"))
    throw new Error(`${app}: its web build could send a real SOS (see runEmergency in src/services/emergency.ts)`);
  const args = [cli, 'export', '--platform', 'web', '--output-dir', out];
  process.exit(spawnSync(process.execPath, args, { cwd: app, env, stdio: 'inherit' }).status ?? 1);
}

const [root, alertUrl, statusUrl, w, h] = process.argv.slice(2);
const width = Number(w), height = Number(h);

// --- the app and the car's data on one local port -------------------------------------------------
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.png': 'image/png', '.ico': 'image/x-icon', '.ttf': 'font/ttf', '.wasm': 'application/wasm', '.mp3': 'audio/mpeg', '.wav': 'audio/wav' };
const LIVE = { '/alert': alertUrl, '/status': statusUrl };
const server = createServer(async (req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (req.method === 'GET' && LIVE[path]) {
    try {
      const r = await fetch(LIVE[path], { signal: AbortSignal.timeout(1000) });
      const body = await r.text();
      res.writeHead(r.status, { 'Content-Type': 'application/json' }).end(body);
    } catch {
      res.writeHead(503).end();
    }
    return;
  }
  const file = join(root, normalize(path));
  const isFile = extname(path) && file.startsWith(normalize(root)) && existsSync(file);
  const isPage = !extname(path) && (req.headers.accept ?? '').includes('text/html'); // app routes
  if (req.method !== 'GET' || (!isFile && !isPage)) return res.writeHead(404).end(); // as a Pi without that endpoint
  const send = isFile ? file : join(root, 'index.html');
  res.writeHead(200, { 'Content-Type': TYPES[extname(send)] ?? 'application/octet-stream' }).end(readFileSync(send));
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const site = `http://127.0.0.1:${server.address().port}`;

// --- the hidden browser ---------------------------------------------------------------------------
const exe = [process.env.ProgramFiles, process.env['ProgramFiles(x86)'], process.env.LOCALAPPDATA].filter(Boolean)
  .flatMap((d) => [join(d, 'Google/Chrome/Application/chrome.exe'), join(d, 'Microsoft/Edge/Application/msedge.exe')])
  .find(existsSync);
if (!exe) throw new Error('phone demo: needs Chrome or Edge');
const profile = mkdtempSync(join(tmpdir(), 'rtdms-phone-'));
const chrome = spawn(exe, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run',
  '--disable-extensions', '--disable-background-networking', '--disable-gpu', '--mute-audio', '--disable-lcd-text', // plain grey text edges: no coloured fringes in the picture
 
  '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });

let stopping = false;
function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  chrome.once('exit', () => {
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); } catch { /* temp folder */ }
    process.exit(code);
  });
  chrome.kill();
  setTimeout(() => process.exit(code), 3000);
}
chrome.once('exit', () => stopping || process.exit(1));
process.on('uncaughtException', (e) => { // never leave the browser behind
  console.error(`phone demo: ${e.message}`);
  stop(1);
});
process.stdout.on('error', () => stop());
const input = createInterface({ input: process.stdin });
input.on('close', () => stop());

const browserUrl = await new Promise((ok) => createInterface({ input: chrome.stderr })
  .on('line', (l) => { const m = /DevTools listening on (ws:\S+)/.exec(l); if (m) ok(m[1]); }));
const ws = new WebSocket(browserUrl);
await new Promise((ok) => { ws.onopen = ok; });
ws.onclose = () => stop(1);
let newest = null, shownAt = 0;
function show() {
  const png = Buffer.from(newest, 'base64'), head = Buffer.alloc(4);
  head.writeUInt32BE(png.length);
  process.stdout.write(Buffer.concat([head, png]));
  newest = null;
  shownAt = Date.now();
}
let n = 0, session, loaded;
const waiting = new Map();
const cdp = (method, params = {}) => new Promise((ok, no) => {
  waiting.set(++n, { ok, no });
  ws.send(JSON.stringify({ id: n, method, params, ...(session ? { sessionId: session } : {}) }));
});
ws.onmessage = ({ data }) => {
  const m = JSON.parse(data);
  if (m.id) {
    const { ok, no } = waiting.get(m.id);
    waiting.delete(m.id);
    if (m.error) no(new Error(m.error.message)); else ok(m.result);
  } else if (m.method === 'Page.loadEventFired') {
    loaded();
  } else if (m.method === 'Page.screencastFrame') {
    // at most 60 pictures a second; the newest one always gets through
    if (!newest) setTimeout(show, Math.max(0, shownAt + 15 - Date.now()));
    newest = m.params.data;
    cdp('Page.screencastFrameAck', { sessionId: m.params.sessionId }).catch(() => {});
  }
};
await cdp('Browser.grantPermissions', { origin: site, permissions: ['geolocation'] });
const { targetInfos } = await cdp('Target.getTargets');
session = (await cdp('Target.attachToTarget', { targetId: targetInfos.find((t) => t.type === 'page').targetId, flatten: true })).sessionId;

const cssW = 390, cssH = Math.round((390 * height) / width); // a normal phone, drawn at the panel's size
await cdp('Emulation.setDeviceMetricsOverride', { width: cssW, height: cssH, deviceScaleFactor: width / cssW, mobile: false });
const settings = { version: 2, state: { consentedAt: 1, onboarded: true, units: 'kmh', baseUrl: site, demo: false,
  paused: false, sound: false, vibration: 'off', crashDetection: false, crashAlarm: false, voiceCheck: false, callTarget: 'off' } };
const contacts = [1, 2].map((i) => ({ id: `${i}`, name: `Demo contact ${i}`, phone: `000${i}` }));
await cdp('Page.enable');
await cdp('Page.addScriptToEvaluateOnNewDocument', {
  source: `localStorage.setItem('sahi.settings', ${JSON.stringify(JSON.stringify(settings))}); localStorage.setItem('sahi.contacts', ${JSON.stringify(JSON.stringify(contacts))});` });
await cdp('Emulation.setGeolocationOverride', { latitude: 0, longitude: 0, accuracy: 5, speed: 0 });
const page = new Promise((ok) => { loaded = ok; });
await cdp('Page.navigate', { url: `${site}/live` });
await page;
await cdp('Page.startScreencast', { format: 'png', maxWidth: width, maxHeight: height });

input.on('line', (line) => {
  const [what, x, y, kmh] = line.split(' ');
  if (what === 'gps') {
    void cdp('Emulation.setGeolocationOverride', { latitude: Number(x), longitude: Number(y), accuracy: 5, speed: Number(kmh) / 3.6 }).catch(() => {});
    return;
  }
  void cdp('Input.dispatchMouseEvent', { type: what === 'down' ? 'mousePressed' : 'mouseReleased', button: 'left', clickCount: 1,
    x: Number(x) * cssW, y: Number(y) * cssH }).catch(() => {});
});
