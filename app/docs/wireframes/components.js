'use strict';

const registry = [];
const register = (section, id, title, frs, states) => {
  registry.push({ id, title, section, frs: frs.split(' '), states });
};
const state = (id, name, html, ...notes) => ({ id, name, html, notes });
const escapeHtml = value => String(value).replace(/[&<>"']/g, char =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);

const icons = {
  eye: 'M2 12s3-6 10-6 10 6 10 6-3 6-10 6-10-6-10-6Z M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
  drive: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z M2 11h20 M8 11l4 4 4-4 M12 15v7',
  path: 'M4 6a2 2 0 1 0 0 .01 M20 18a2 2 0 1 0 0 .01 M4 8v9a3 3 0 0 0 6 0V7a3 3 0 0 1 6 0v11h2',
  settings: 'M3 6h18M3 12h18M3 18h18M8 3v6m8 0v6m-7 0v6',
  next: 'm9 5 7 7-7 7', back: 'M20 12H4m7-7-7 7 7 7',
  pause: 'M7 5h3v14H7z M14 5h3v14h-3z', play: 'm8 5 11 7-11 7Z',
  focus: 'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5 M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  check: 'm4 12 5 5L20 6', phone: 'M5 3h4l2 5-3 2c1 3 3 5 6 6l2-3 5 2v4c0 2-2 2-4 2C9 20 4 15 3 7c0-2 0-4 2-4Z',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0',
  clip: 'M3 5h18v14H3z M3 9h18m-13-4 3 4m4-4 3 4', pin: 'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z M14 10a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z',
  unit: 'M4 6h16v12H4z M15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0Z M6 9h.01',
  person: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z M4 21v-2a8 8 0 0 1 16 0v2',
  shield: 'm12 3 8 3v5c0 5-4 8-8 10-4-2-8-5-8-10V6z m-4 9 3 3 5-6',
};
const icon = name => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[name]}"/></svg>`;
const btn = (label, go, kind = 'secondary') => `<button type="button" class="button ${kind}" data-go="${go}">${label}</button>`;
const primary = (label, go) => btn(label, go, 'primary');
const card = (html, cls = '') => `<section class="card ${cls}">${html}</section>`;
const heading = (title, copy = '') => `<h1>${title}</h1>${copy ? `<p>${copy}</p>` : ''}`;
const titleCard = (title, copy, extra = '', cls = '') => card(heading(title, copy) + extra, cls);
const stack = (...actions) => `<div class="actions">${actions.join('')}</div>`;
const head = (title, back) => `<header class="phone-head">${back ? `<button type="button" aria-label="Back" data-go="${back}">${icon('back')}</button>` : ''}<strong>${title}</strong></header>`;
const row = (label, detail = '', go = '', glyph = '', incident = '') => {
  const body = `${glyph ? icon(glyph) : ''}<span>${label}${detail ? `<small>${detail}</small>` : ''}</span>${go ? icon('next') : ''}`;
  return go ? `<button type="button" class="row" data-go="${go}"${incident ? ` data-incident="${incident}"` : ''}>${body}</button>` : `<div class="row">${body}</div>`;
};
const list = (title, ...rows) => card((title ? `<h2>${title}</h2>` : '') + rows.join(''), 'list');
const page = (title, back, ...cards) => head(title, back) + cards.join('');
const chip = (label, glyph = '') => `<span class="chip">${glyph ? icon(glyph) : ''}${label}</span>`;
const tabs = active => `<nav class="tabs" aria-label="Sahi tabs">${[
  ['Drive', 'B1/ready', 'drive'], ['Trips', 'D1/filled', 'path'], ['Settings', 'E1/default', 'settings'],
].map(([name, go, glyph]) => `<button type="button" data-go="${go}" ${name === active ? 'aria-current="page"' : ''}>${icon(glyph)}${name}</button>`).join('')}</nav>`;
const field = (label, value = '', type = 'text', hint = '') => `<label class="field">${label}<input type="${type}" value="${escapeHtml(value)}" placeholder="${escapeHtml(hint)}"></label>`;
const segments = (label, options, selected, setting = '') => `<fieldset class="segments"><legend>${label}</legend><div>${options.map(value =>
  `<button type="button" aria-pressed="${value === selected}" data-choice="${escapeHtml(value)}" data-setting="${setting}">${value}</button>`).join('')}</div></fieldset>`;
const toggle = (label, checked = true, setting = '') => `<label class="toggle">${label}<input type="checkbox" role="switch" ${checked ? 'checked' : ''} data-setting="${setting}"></label>`;
const progress = (label, value, max = 100) => `<progress aria-label="${label}" value="${value}" max="${max}"></progress>`;
const hold = (round = false) => `<div class="hold-wrap"><button type="button" class="hold ${round ? 'round' : ''}" data-hold data-go="C1/manual" aria-label="Hold for SOS, 2 seconds">${round ? '<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="47" pathLength="1"/></svg>' : ''}<span>${round ? 'SOS' : 'Hold for SOS <small>2 seconds</small>'}</span></button>${round ? '<small>Hold 2 seconds</small>' : ''}</div>`;
const circleControl = (label, glyph, go) => `<div class="hold-wrap"><button type="button" class="circle-control" aria-label="${label}" data-go="${go}">${icon(glyph)}</button><small>${label}</small></div>`;

const baseFace = { lid: 0, x: 0, y: 0, pupil: 1, mouth: 1, yawn: 0, beam: 0, phone: 0, sink: 0 };
const faces = {
  ok: {}, drive: { beam: 1 }, away: { x: 1, mouth: .3 },
  phone: { x: .75, y: .75, mouth: -.5, phone: 1 },
  drowsy: { lid: .66, y: .35, yawn: 1, sink: 6 },
  max: { lid: 1, mouth: -.6, sink: 9 }, noFace: { pupil: 0, mouth: .3 },
  offline: { lid: .5, pupil: 0, mouth: .3 }, paused: { lid: 1, mouth: .7 }, closed: { lid: 1 },
};
let svgId = 0;
function car(face = 'ok', cls = '') {
  const p = { ...baseFace, ...faces[face] };
  const offline = face === 'offline';
  const paint = part => `var(--car-${offline ? 'off-' : ''}${part})`;
  const eyes = [88, 212].map(x => {
    const id = 'eye-' + ++svgId;
    return `<clipPath id="${id}"><circle cx="${x}" cy="146" r="25"/></clipPath>
      <circle cx="${x}" cy="146" r="42" fill="#FFF0A8" opacity="${p.beam * .42}"/>
      <circle cx="${x}" cy="146" r="30" fill="var(--car-ink)"/>
      <g clip-path="url(#${id})"><circle cx="${x}" cy="146" r="25" fill="#FFFDF2"/>
        <g opacity="${p.pupil}" transform="translate(${x + p.x * 11} ${146 + p.y * 11})"><circle r="12" fill="var(--car-ink)"/><circle cx="4" cy="-5" r="4" fill="#FFFFFF"/></g>
        <rect x="${x - 27}" y="${70 + p.lid * 50}" width="54" height="46" fill="${paint('body')}"/>
        <rect x="${x - 27}" y="${116 + p.lid * 50}" width="54" height="5" fill="var(--car-ink)"/>
      </g>`;
  }).join('');
  return `<svg class="car ${cls}" data-face="${face}" aria-hidden="true" viewBox="0 0 300 250">
    <ellipse cx="150" cy="234" rx="120" ry="8" fill="#000000" opacity=".16"/>
    <rect x="40" y="172" width="42" height="62" rx="12" fill="var(--tyre,var(--car-tyre))"/>
    <rect x="218" y="172" width="42" height="62" rx="12" fill="var(--tyre,var(--car-tyre))"/>
    <g transform="translate(0 ${p.sink})">
      <rect x="44" y="82" width="34" height="22" rx="10" fill="${paint('dark')}"/>
      <rect x="222" y="82" width="34" height="22" rx="10" fill="${paint('dark')}"/>
      <path fill="${paint('body')}" d="M74 104C80 54 92 32 118 28Q150 24 182 28C208 32 220 54 226 104Z"/>
      <path fill="#17312F" d="M88 100C93 62 101 46 121 43Q150 40 179 43C199 46 207 62 212 100Z"/>
      <path fill="#0E2220" d="M106 100v-16q0-12 12-12h6q12 0 12 12v16zM164 100v-16q0-12 12-12h6q12 0 12 12v16z"/>
      <path fill="#FFFFFF" opacity=".09" d="M103 100L121 43h17L120 100z"/>
      <rect x="139" y="46" width="22" height="10" rx="5" fill="#06100F"/>
      <circle cx="150" cy="51" r="3" fill="${offline ? '#C9D2CF' : '#46E39A'}"/>
      <path fill="${paint('body')}" d="M42 134C44 110 58 98 84 96H216C242 98 256 110 258 134L262 178C263 201 253 210 236 210H64C47 210 37 201 38 178Z"/>
      <path fill="${paint('light')}" d="M66 108C92 99 208 99 234 108C222 120 186 124 150 124C114 124 78 120 66 108Z"/>
      <path fill="${paint('dark')}" d="M38.5 176H261.5L262 180C263 201 253 210 236 210H64C47 210 37 201 38 180Z"/>
      <rect x="125" y="181" width="50" height="21" rx="5" fill="#FFFFFF"/>
      <text class="plate" x="150" y="196.5" text-anchor="middle" fill="var(--car-ink)">SAHI</text>
      <path fill="var(--car-ink)" opacity="${1 - p.yawn}" transform="translate(0 156) scale(1 ${p.mouth}) translate(0 -156)" d="M124 146H176C175 160 166 167 150 167C134 167 125 160 124 146Z"/>
      <rect x="137" y="141" width="26" height="30" rx="13" fill="var(--car-ink)" opacity="${p.yawn}"/>
      ${eyes}
    </g>
    ${p.phone ? '<g transform="translate(222 160) rotate(14 23 41)"><rect width="46" height="82" rx="9" fill="#06100F"/><rect x="5" y="6" width="36" height="70" rx="5" fill="#FFFFFF"/><rect x="11" y="14" width="24" height="6" rx="3" fill="#8FA3A0"/><rect x="11" y="25" width="16" height="6" rx="3" fill="#8FA3A0"/></g>' : ''}
  </svg>`;
}

function drivePath(events = [], at = null) {
  const mid = x => 43 + Math.sin(x / 352 * 7) * 9;
  const depth = { short_beep: 34, repeated: 46, continuous: 52, max: 56, gap: 24 };
  const lineY = x => mid(x) + Math.max(0, ...events.map(e => depth[e.kind] * Math.exp(-(((x - e.x) / 13) ** 2))));
  const xs = Array.from({ length: 89 }, (_, i) => i * 4);
  const line = (points, fn) => points.map(x => `${x} ${fn(x).toFixed(1)}`).join('L');
  const area = (a, b) => `M${line(xs, x => mid(x) + a)}L${line([...xs].reverse(), x => mid(x) + b)}Z`;
  return `<svg class="drive-path" viewBox="0 0 352 124" role="img" aria-label="${events.length ? 'Trip path with marked events' : 'Steady trip path'}">
    <path d="${area(-23, 23)}" fill="var(--path-low)"/><path d="${area(-23, 15)}" fill="var(--path-band)"/>
    <path d="M${line(xs.filter(x => x >= 16 && x <= 336), lineY)}" stroke="var(--path-line)" fill="none" stroke-width="3"/>
    ${[16, 336].map(x => `<circle cx="${x}" cy="${lineY(x)}" r="4" fill="var(--path-line)"/>`).join('')}
    ${events.map(({ x, kind }) => `<g transform="translate(${x} ${lineY(x)})" class="marker ${kind}"><circle r="11"/><path d="${kind === 'repeated' ? 'M-5-2Q0 4 5-2M-3 1l-2 3M0 2v4M3 1l2 3' : kind === 'gap' ? 'M-5 0h10' : 'M-5 0h10m-4-4 4 4-4 4'}"/></g>`).join('')}
    ${at === null ? '' : `<path class="cursor" d="M${at} 8v100"/>`}
  </svg>`;
}
const sampleEvents = [{ x: 64, kind: 'short_beep' }, { x: 194, kind: 'repeated' }];
const tripCard = (label, meta, score, go, events = sampleEvents) => `<button type="button" class="card trip-card" data-go="${go}"><span class="trip-copy"><span><strong>${label}</strong><small>${meta}</small></span><span class="trip-score">${score}<small>score</small></span></span>${drivePath(events)}</button>`;
function weekChart() {
  const points = [[27, 90], [87, 64], [147, 38], [207, 50], [267, 30], [325, 48]];
  return `<svg class="drive-path" viewBox="0 0 352 110" role="img" aria-label="Weekly scores improved overall across six sample weeks">
    <path d="M0 22H352V77H0Z" fill="var(--path-band)"/><polyline points="${points.join(' ')}" fill="none" stroke="var(--path-line)" stroke-width="3"/>
    ${points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="5" fill="var(--surface)" stroke="var(--path-line)" stroke-width="3"/>`).join('')}
  </svg>`;
}
const countRing = seconds => `<div class="count-ring" role="timer" aria-label="${seconds} seconds remaining" data-count="${seconds}"><svg viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="108"/><circle class="time-arc" cx="120" cy="120" r="108" pathLength="1"/></svg><span aria-hidden="true">${seconds}</span></div>`;
const scoreRing = score => `<div class="score-ring"><svg viewBox="0 0 150 84" aria-hidden="true"><path d="M10 75a65 65 0 0 1 130 0"/><path class="score-arc" pathLength="100" stroke-dasharray="${score} 100" d="M10 75a65 65 0 0 1 130 0"/></svg><strong aria-label="${score} out of 100">${score}</strong></div>`;

const cameraArt = (kind, label) => `<span class="camera ${kind}" ${label ? `role="img" aria-label="${label}"` : 'aria-hidden="true"'}>
  <svg viewBox="0 0 320 190" aria-hidden="true" preserveAspectRatio="xMidYMid slice">
    <rect width="320" height="190" fill="#202725"/><path d="M0 122V24l82 38v45zm320 0V24l-82 38v45z" fill="#505A56"/>
    <path d="M95 190v-80q0-18 13-23V50q0-38 52-38t52 38v37q13 5 13 23v80" fill="#343D39"/>
    <path d="M72 190c8-35 35-50 61-56h54c29 6 53 21 61 56" fill="#69716D"/>
    <path d="M145 120h30v26q-15 12-30 0z" fill="#858D88"/>
    <path d="M119 78c0-28 15-45 41-45s41 17 41 45l-4 23q-12 30-37 30t-37-30z" fill="#ADB3AF"/>
    <path d="M119 80q-15-56 37-58 53-2 45 58l-12-22q-30 15-57-4z" fill="#373E3B"/>
    <path d="${kind === 'closed' ? 'M137 87l14 2m18 0 14-2' : 'M136 87q8-9 16 0q-8 8-16 0m32 0q8-9 16 0q-8 8-16 0'}M152 109q8 3 16 0M158 87l-3 13h7" fill="none" stroke="#414946" stroke-width="2.5" stroke-linecap="round"/>
    ${kind === 'clip' ? '' : '<path d="M105 60V38h23m64 0h23v22m0 59v22h-23m-64 0h-23v-22" fill="none" stroke="#F2F7F5" stroke-width="2"/>'}
  </svg>${label ? `<small>${label}</small>` : ''}</span>`;
