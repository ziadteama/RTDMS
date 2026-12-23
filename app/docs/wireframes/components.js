'use strict';

const registry = [];
const register = (section, id, title, frs, states) => {
  registry.push({ id, title, section, frs: frs.split(' '), states });
};
const state = (id, name, html, ...notes) => ({ id, name, html, notes });
const escapeHtml = value => String(value).replace(/[&<>"']/g, char =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);

const icons = {
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 2',
  sent: 'M3 4l19 8-19 8 3-8z M6 12h16',
  delivered: 'm2 12 4 4L16 6m-6 7 3 3L23 6',
  unknown: 'M8 8a4 4 0 1 1 6 3.5q-2 1-2 3M12 19h.01',
  failed: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9l6 6m0-6-6 6',
  minus: 'M5 12h14',
  sms: 'M5 4h14q3 0 3 3v8q0 3-3 3H9l-6 4V7q0-3 2-3M7 9h11M7 13h7',
  update: 'M5 19h14M12 3v12L6 9m6 6 6-6',
  retry: 'M4 10a8.5 8.5 0 1 1 1 7M4 4v6h6',
  lock: 'M7 10V7a5 5 0 0 1 10 0v3M5 10h14v11H5zM12 14v3',
  heart: 'M12 21 4 13C-3 5 7 0 12 7c5-7 15-2 8 6Z',
  trash: 'M3 6h18M9 3h6M6 6l1 15h10l1-15M10 10v7m4-7v7',
  share: 'M12 14V2L7 7m5-5 5 5M5 11H3v10h18V11h-2',
  bluetooth: 'm5 6 13 12-6 4V2l6 4L5 18',
  away: 'M4 12h16m-6-6 6 6-6 6',
  heavy: 'M3 9q9 10 18 0M6 12l-2 3m8-1v4m6-6 2 3',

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
const dock = (...actions) => card(stack(...actions), 'dock');
const scene = (art, label = '') => card(art + (label ? `<small>${label}</small>` : ''), 'scene');
const sheet = (background, ...contents) => `<div class="sheet" data-under="${background}">${contents.join('')}</div>`;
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

function drivePath(events = [], at = null, compact = false) {
  const mid = x => (compact ? 18 : 43) + Math.sin(x / 352 * 7) * (compact ? 5 : 9);
  const depth = { short_beep: 34, repeated: 46, continuous: 52, max: 56, gap: 24 };
  const lineY = x => mid(x) + Math.max(0, ...events.map(e => depth[e.kind] * (compact ? .48 : 1) * Math.exp(-(((x - e.x) / 13) ** 2))));
  const xs = Array.from({ length: 89 }, (_, i) => i * 4);
  const line = (points, fn) => points.map(x => `${x} ${fn(x).toFixed(1)}`).join('L');
  const area = (a, b) => `M${line(xs, x => mid(x) + a)}L${line([...xs].reverse(), x => mid(x) + b)}Z`;
  return `<svg class="drive-path" viewBox="0 0 352 ${compact ? 64 : 124}" role="img" aria-label="${events.length ? 'Trip path with marked events' : 'Steady trip path'}">
    <path d="${area(compact ? -12 : -23, compact ? 12 : 23)}" fill="var(--path-low)"/><path d="${area(compact ? -12 : -23, compact ? 8 : 15)}" fill="var(--path-band)"/>
    <path d="M${line(xs.filter(x => x >= 16 && x <= 336), lineY)}" stroke="var(--path-line)" fill="none" stroke-width="3"/>
    ${[16, 336].map(x => `<circle cx="${x}" cy="${lineY(x)}" r="4" fill="var(--path-line)"/>`).join('')}
    ${at === null ? '' : `<path class="cursor" d="M${at} 8v100"/>`}
    ${events.map(({ x, kind }) => `<g transform="translate(${x} ${lineY(x)})" class="marker ${kind}"><circle r="14"/><path d="${kind === 'repeated' ? 'M-6-2Q0 5 6-2M-3 1l-2 3M0 2v4M3 1l2 3' : kind === 'gap' ? 'M-5 0h10' : 'M-5 0h10m-4-4 4 4-4 4'}"/></g>`).join('')}

  </svg>`;
}
const pathX = minute => 16 + 320 * minute / 46;
const sampleEvents = [{ x: pathX(4), kind: 'short_beep' }, { x: pathX(21), kind: 'repeated' }];
const tripCard = (label, meta, score, go, events = sampleEvents) => `<button type="button" class="card trip-card" data-go="${go}"><span class="trip-copy"><span><strong>${label}</strong><small>${meta}</small></span><span class="trip-score">${score}<small>score</small></span></span>${drivePath(events, null, true)}</button>`;
function weekChart() {
  const points = [[27, 90], [87, 64], [147, 38], [207, 50], [267, 30], [325, 48]];
  return `<svg class="drive-path" viewBox="0 0 352 110" role="img" aria-label="Weekly scores improved overall across six weeks">
    <path d="M0 22H352V77H0Z" fill="var(--path-band)"/><path d="M0 22h352M0 77h352" stroke="var(--path-line)" stroke-dasharray="2 6" opacity=".7"/><polyline points="${points.join(' ')}" fill="none" stroke="var(--path-line)" stroke-width="3"/>
    ${points.map(([x, y]) => `<circle cx="${x}" cy="${y}" r="${x===325 ? 8 : 5}" fill="var(--surface)" stroke="var(--path-line)" stroke-width="3"/>`).join('')}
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
    <path d="M79 155l50 35h25l-65-44z" fill="#343D39"/>
    <path d="M132 75q12-7 21-1m14 0q10-6 21 1" fill="none" stroke="#414946" stroke-width="3" stroke-linecap="round"/>
    ${kind === 'closed' ? '' : '<g fill="#202725"><circle cx="144" cy="87" r="3"/><circle cx="176" cy="87" r="3"/></g>'}
    ${kind === 'clip' ? '' : '<path d="M105 60V38h23m64 0h23v22m0 59v22h-23m-64 0h-23v-22" fill="none" stroke="#F2F7F5" stroke-width="2"/>'}
  </svg>${label ? `<small>${label}</small>` : ''}</span>`;

const signature = `<svg role="img" aria-label="Sahi" class="signature" viewBox="119 31 456 140"><g transform="translate(161 100) scale(2.1) translate(-54 -54)" fill="#63D2C8">
    <path fill="none" stroke="#63D2C8" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" d="M57 39 A10.25 10.25 0 0 0 57 59.5 A10.25 10.25 0 0 1 57 80 H43"/>
    <circle cx="62" cy="28" r="5"/>
  </g>
  <g fill="#F2F7F5" transform="translate(256 47)">
    <path d="M80 28 L63 32 C60 21 52 14 39 14 C28 14 20 19 20 27 C20 35 26 38 37 41 L54 46 C72 51 82 58 82 75 C82 95 65 108 41 108 C19 108 3 96 0 77 L18 74 C21 86 29 92 42 92 C55 92 64 86 64 77 C64 69 58 66 46 63 L28 58 C11 53 2 45 2 29 C2 10 18 -2 40 -2 C61 -2 76 9 80 28 Z"/>
    <path fill-rule="evenodd" d="M101 51 C104 34 117 25 137 25 C159 25 171 35 171 56 V106 H156 V95 C150 104 140 108 127 108 C110 108 99 98 99 84 C99 68 110 61 131 58 L154 55 C154 44 148 40 137 40 C127 40 120 44 118 55 Z M154 68 L134 71 C122 73 116 76 116 83 C116 90 121 94 130 94 C144 94 154 85 154 72 Z"/>
    <path d="M196 106 V0 H213 V37 C218 29 227 25 238 25 C259 25 269 39 269 60 V106 H252 V62 C252 48 246 41 234 41 C221 41 213 50 213 65 V106 Z"/>
    <path d="M295 28 H312 V106 H295 Z"/>
    <path fill="#63D2C8" d="M293 4 A10.5 10.5 0 1 0 314 4 A10.5 10.5 0 1 0 293 4 Z"/>
  </g>
</svg>`;

// Illustrations share a 320 × 200 drawing surface and the same unit, lens and phone.
const drawing = (content, label = '') => `<svg class="drawing" viewBox="0 0 320 200" ${label ? `role="img" aria-label="${label}"` : 'aria-hidden="true"'}>${content}</svg>`;
const emblem = (glyph, x, y, size = 28) => `<g transform="translate(${x} ${y}) scale(${size / 24})"><path class="icon" d="${icons[glyph]}"/></g>`;
const road = `<svg class="road" viewBox="0 0 352 200" preserveAspectRatio="none" aria-hidden="true">
  <path fill="var(--panel-calm-bg)" d="M0 71Q69 37 130 53T235 49T352 54V200H0Z"/>
  <path fill="var(--path-low)" d="M0 99Q90 50 206 80T352 68V200H0Z"/>
  <path fill="var(--path-band)" d="M0 98Q60 122 191 93T352 91V200H0Z"/>
  <path fill="var(--surface-raised)" d="M0 200C6 128 321 132 180 75C342 122 147 138 352 200Z"/>
  <path d="M158 200C127 146 325 126 180 75" fill="none" stroke="var(--text)" stroke-width="3" stroke-dasharray="14 12"/>
</svg>`;
const onRoad = face => `<div class="on-road">${road}${car(face)}</div>`;
const badgeArt = glyph => `<circle cx="257" cy="42" r="32" fill="var(--surface)" /><circle cx="257" cy="42" r="27" fill="var(--surface-raised)"/>${emblem(glyph,243,28)}`;
function unitArt(mode = 'check') {
  const off = ['failed','minus','bluetooth','clock'].includes(mode);
  const press = mode === 'button';
  return drawing(`
    <path d="M0 176Q160 146 320 176M24 183Q160 159 296 183" stroke="var(--text-tertiary)" opacity=".55" fill="none"/>
    <path fill="#3A4A46" d="M117 164q0-9 12-10l14-4v-18h34v18l14 4q12 1 12 10z"/>
    <rect x="112" y="162" width="96" height="7" rx="3" fill="#080C0B"/>
    <rect x="45" y="49" width="230" height="96" rx="29" fill="#74827E"/>
    <rect x="44" y="54" width="232" height="96" rx="29" fill="#3A4A46"/>
    <rect x="49" y="58" width="222" height="84" rx="25" fill="#10201D"/>
    <rect x="53" y="62" width="214" height="76" rx="22" fill="#080C0B"/>
    ${[0,1,2,3,4].map(i=>`<rect x="${65+i*6}" y="94" width="3" height="14" rx="1.5" fill="#3A4A46"/>`).join('')}
    <g transform="translate(145 100)">
      <circle r="43" fill="#171E1C" stroke="#74827E" stroke-width="2"/>
      <circle r="36" stroke="#3A4A46" stroke-width="5" stroke-dasharray="1 3" fill="#080C0B"/>
      <circle r="27" fill="#10201D" stroke="#1F8D86"/>
      <circle r="19" fill="#080C0B"/><circle r="10" fill="#25302D"/>
      <path d="M-21 1A21 21 0 0 1 0-21" stroke="#63D2C8" stroke-width="3" fill="none"/>
      <circle cx="9" cy="-8" r="5" fill="#C9F2DB"/><circle cx="-7" cy="9" r="3" fill="#35B6AD"/>
    </g>
    <rect x="219" y="75" width="16" height="5" rx="2.5" fill="${off?'#74827E':'#4FD3A0'}"/>
    <circle cx="227" cy="107" r="15" fill="#25302D" stroke="${press?'#63D2C8':'#74827E'}" stroke-width="2"/>
    <circle cx="227" cy="107" r="5" fill="none" stroke="#B9C6C2"/>
    ${press ? `<path d="M227 125v26h44M227 71V29h-44" stroke="currentColor" stroke-width="1.5" fill="none"/><text x="176" y="34" text-anchor="end">Light</text><text x="278" y="156">Pair</text>` : badgeArt(mode)}
  `, press ? 'The pairing button is just below the light on the right.' : 'Dashboard camera unit');
}
const qrArt = () => drawing(`<path d="M61 47V9h38m122 0h38v38m0 106v38h-38m-122 0H61v-38" fill="none" stroke="var(--brand)" stroke-width="4"/>
  <rect x="84" y="16" width="152" height="168" rx="12" fill="#FFFFFF" stroke="#B9C6C2"/>
  <g transform="translate(107.5 31) scale(5)" fill="#080C0B">
    ${[[0,0],[14,0],[0,14]].map(([x,y])=>`<path transform="translate(${x} ${y})" fill-rule="evenodd" d="M0 0h7v7H0zM1 1h5v5H1zM2 2h3v3H2z"/>`).join('')}
    <path d="M8 0h2v2H8zm3 1h2v4h-1V3h-1zM8 3h2v4H8zm3 3h2v2h-2zM0 8h4v1H0zm5 0h4v2H5zm5 1h3v2h-3zm4-1h2v2h-2zm3 0h4v1h-4zM0 10h2v3H1v-1H0zm3 0h1v2h2v1H3zm3 1h3v2H6zm3 1h5v3h-2v-2H9zm6-1h4v1h-3v2h-1zm5-1h1v5h-2v-2h1zM8 14h2v4H8zm3 2h2v3h-2zm3 0h4v2h-4zm3-3h1v2h-1zm2 3h2v4h-2zM8 19h2v2H8zm3 1h5v1h-5zm5-1h2v1h-2z"/>
  </g><text x="160" y="164" color="#10201D" text-anchor="middle">Pairing code</text>`);
function phoneArt(glyph, switches = false) {
  return drawing(`<rect x="100" y="6" width="120" height="188" rx="22" fill="#080C0B" stroke="#74827E" stroke-width="2"/>
    <rect x="106" y="12" width="108" height="176" rx="17" fill="#25302D"/>
    <circle cx="160" cy="21" r="4" fill="#080C0B"/><path stroke="white" d="M140 181h40"/>
    ${switches ? `<g color="#63D2C8">${emblem(glyph,144,34,32)}</g>${[82,122].map(y=>`<g transform="translate(71 ${y})"><rect width="178" height="36" rx="10" fill="#C9F2DB"/><path stroke="#0F6F6A" stroke-width="4" d="M14 14h68m-68 8h40"/><rect x="129" y="8" width="35" height="20" rx="10" fill="#0F6F6A"/><circle cx="154" cy="18" r="7" fill="white"/></g>`).join('')}` :
    `<g color="#63D2C8">${emblem('person',138,39,44)}</g>
    <path d="M139 100h42m-53 16h64" stroke="#A7B7B2" stroke-width="5" stroke-linecap="round"/>
    <rect x="124" y="139" width="72" height="19" rx="9" fill="#63D2C8"/>${badgeArt(glyph)}`}`);
}
function envelope(glyph = 'sms') {
  return drawing(`<path fill="#0F6F6A" d="M68 81l92-60 92 60v92H68Z"/>
    <rect x="90" y="31" width="140" height="120" rx="12" fill="#C9F2DB"/>
    <g color="#10201D">${emblem(glyph,140,52,40)}</g>
    <path fill="#35B6AD" d="M68 81l92 52 92-52v82q0 12-12 12H80q-12 0-12-12Z"/>
    <path fill="#63D2C8" d="M70 170l80-52q10-6 20 0l80 52q-3 5-10 5H80q-7 0-10-5Z"/>`);
}
const film = glyph => drawing(`<rect x="53" y="30" width="214" height="140" rx="16" fill="#080C0B" stroke="#74827E"/>
  <rect x="60" y="51" width="200" height="98" rx="6" fill="#25302D"/>
  ${[38,155].flatMap(y=>Array.from({length:10},(_,i)=>`<rect x="${65+i*20}" y="${y}" width="10" height="7" rx="2" fill="#74827E"/>`)).join('')}
  <circle cx="160" cy="100" r="32" fill="#63D2C8"/><g color="#10201D">${emblem(glyph,144,84,32)}</g>`);

function watchArt() {
  return drawing(`<path d="M123 4h74l5 192h-84Z" fill="#74827E"/>
    <rect x="222" y="68" width="9" height="24" rx="4" fill="#74827E"/>
    <rect x="94" y="30" width="132" height="140" rx="36" fill="#25302D" stroke="#74827E" stroke-width="3"/>
    <rect x="101" y="37" width="118" height="126" rx="30" fill="#080C0B"/>
    <g color="#63D2C8">${emblem('heart',132,70,56)}</g>`);
}
const dataJourney = (start, end) => `<svg viewBox="0 0 312 72" class="journey" aria-hidden="true">
  <path d="M36 36H110C126 36 126 14 142 14S158 58 174 58S190 36 206 36H276" stroke="var(--brand)" stroke-width="3" stroke-dasharray="4 7" stroke-linecap="round" fill="none"/>
  ${[start, end].map((glyph,i)=>`<circle cx="${i?280:32}" cy="36" r="28" fill="var(--surface)"/>${emblem(glyph,i?266:18,22)}`).join('')}
</svg>`;
