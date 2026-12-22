'use strict';

const sections = {
  A: 'First run', B: 'Drive', C: 'SOS', D: 'Trips', E: 'Settings', F: 'Emergency contact mode',
};
const screenById = new Map(registry.map(screen => [screen.id, screen]));
const view = document.querySelector('#view');
const boardLink = document.querySelector('#board-link');
const prototypeLink = document.querySelector('#prototype-link');
const themeToggle = document.querySelector('#theme-toggle');
const settings = new Map();
const app = {
  boardHash: '#board', prototypeHash: '#p-A1-role', current: null, origin: null,
  trail: [], holdFrame: 0, liveFrame: 0, playbackFrame: 0, sosReturn: 'B1/ready',
  signedInContact: false, fromPush: false, dispute: '', score: 91, incident: 'drowsy', category: 'Looking away',
};
document.querySelector('#brand-icon').innerHTML = icon('eye');

function setTheme(theme) {
  document.documentElement.dataset.phones = theme;
  themeToggle.textContent = theme === 'dark' ? 'Light phones' : 'Dark phones';
  themeToggle.setAttribute('aria-pressed', String(theme === 'light'));
  settings.set('theme', theme === 'dark' ? 'Dark' : 'Light');
  view.querySelectorAll('[data-setting=theme]').forEach(button =>
    button.setAttribute('aria-pressed', String(button.dataset.choice === settings.get('theme'))));
}
themeToggle.addEventListener('click', () => setTheme(document.documentElement.dataset.phones === 'dark' ? 'light' : 'dark'));

const screenHtml = entry => entry.render ? entry.render() : entry.html;
const hashFor = (screen, entry) => '#p-' + screen.id + '-' + entry.id;
function findRoute(hash) {
  const [, mode, id, variant] = hash.match(/^#(p)(?:-([A-F]\d+))?(?:-(.+))?$/) || [];
  if (!mode) return null;
  const screen = screenById.get(id) || registry[0];
  return { screen, entry: screen.states.find(item => item.id === variant) || screen.states[0] };
}
function phone(entry, preview = false) {
  const markup = screenHtml(entry);
  const tabBar = markup.match(/<nav class="tabs"[\s\S]*?<\/nav>$/)?.[0] || '';
  const contents = tabBar ? markup.slice(0, -tabBar.length) : markup;
  return `<div class="phone" ${preview ? 'aria-hidden="true"' : 'aria-label="Android phone"'}>
    <div class="status-bar" aria-hidden="true"><span>17:34</span><svg viewBox="0 0 47 14" fill="none" stroke="currentColor" stroke-width="1.4"><path d="M1 12l9-9v9Zm14-6q6-5 12 0m-10 2q4-3 8 0m-6 2q2-1 4 0"/><rect x="31" y="3" width="12" height="8" rx="2"/><path d="M45 6v2m-12-3h8v4h-8z" fill="currentColor"/></svg></div>
    <div class="phone-viewport" ${preview ? '' : 'tabindex="0" aria-label="Screen contents"'}>${preview ? `<div class="preview-content" inert>${contents}</div>` : contents}</div>${preview && tabBar ? `<div class="preview-content" inert>${tabBar}</div>` : tabBar}
    <div class="gesture" aria-hidden="true"></div>
  </div>`;
}
function board(section) {
  app.boardHash = section ? '#board-' + section : '#board';
  boardLink.href = app.boardHash;
  boardLink.setAttribute('aria-current', 'page');
  prototypeLink.removeAttribute('aria-current');
  const visible = registry.filter(screen => !section || screen.section === section);
  const stateCount = visible.reduce((count, screen) => count + screen.states.length, 0);
  const filters = [['', 'All'], ...Object.keys(sections).map(key => [key, key])];
  view.innerHTML = `<div class="review-head"><div><h1>Sahi 1.0 wireframes</h1><p>${visible.length} screens · ${stateCount} states</p></div></div>
    <div class="tools"><nav class="filters" aria-label="Filter by section">${filters.map(([key, label]) =>
      `<a class="filter-link" href="#board${key ? '-' + key : ''}" ${key === section ? 'aria-current="page"' : ''}>${key ? key + ' · ' + sections[key] : label}</a>`).join('')}</nav>
      <label>Jump to screen<select id="jump"><option value="">Choose a screen</option>${registry.map(screen =>
        `<option value="${screen.id}">${screen.id} · ${escapeHtml(screen.title)}</option>`).join('')}</select></label>
    </div>` +
    Object.entries(sections).filter(([key]) => !section || key === section).map(([key, title]) => {
      const screens = visible.filter(screen => screen.section === key);
      return `<section aria-labelledby="section-${key}"><div class="section-head"><h2 id="section-${key}">${key} · ${title}</h2><small>${screens.length} screens</small></div>
        <div class="board-grid">${screens.flatMap(screen => screen.states.map((entry, index) =>
          `<figure class="variant" ${index === 0 ? `id="screen-${screen.id}"` : ''}><figcaption>
            <span class="screen-label"><small>${screen.id}</small><strong>${escapeHtml(screen.title)}</strong></span>
            <span>${escapeHtml(entry.name)}</span><span class="frs">${screen.frs.join(' · ')}</span>
          </figcaption><a class="variant-link" href="${hashFor(screen, entry)}" aria-label="Open ${screen.id} ${escapeHtml(entry.name)} in prototype">
            ${phone(entry, true)}</a></figure>`)).join('')}</div></section>`;
    }).join('');
  document.querySelector('#jump').addEventListener('change', event => {
    const id = event.target.value;
    if (!id) return;
    if (!document.getElementById('screen-' + id)) {
      history.replaceState(null, '', '#board-' + id[0]);
      render();
    }
    document.getElementById('screen-' + id)?.scrollIntoView();
  });
}
function simulations(screen) {
  const controls = {
    A3: [['Permission blocked', 'A3/blocked']],
    A5: [['Code accepted', 'A5/paired'], ['Wrong code', 'A5/wrong-code'], ['Belongs to another phone', 'A5/owned']],
    C2: [['Results arrive', 'C2/mixed'], ['See the contact’s SMS', 'C6/sos']],
    C3: [['Messages sent', 'C3/sent'], ['See the contact’s SMS', 'C6/all-clear']],
    E3: [['Download finished', 'E3/restarting'], ['Update succeeded', 'E3/done'], ['Update failed to start', 'E3/rollback']],
    B1: [['Start driving', 'B2/default'], ['End trip', 'D2/scored'], ['Lock phone', 'B4/monitoring']],
    B2: [['Simulate looking away', 'B3/away'], ['Simulate possible crash', 'C1/crash'], ['Park', 'B1/ready'], ['End trip', 'D2/scored']],
    B3: [['Clear alert', 'B2/default'], ['Simulate driver not responding', 'C1/not-responding'], ['End trip', 'D2/scored']],
    F5: [['Simulate push', 'F4/alert'], ['Open sample inbox', 'F5/list']],
  }[screen.id];
  if (!controls) return '';
  return `<section class="annotation simulation"><h2>Simulation</h2><div class="sim-controls">${controls.map(([label, target]) =>
    `<button type="button" class="tool" data-sim data-go="${target}">${label}</button>`).join('')}</div></section>`;
}
function prototype(screen, entry) {
  app.prototypeHash = hashFor(screen, entry);
  prototypeLink.href = app.prototypeHash;
  prototypeLink.setAttribute('aria-current', 'page');
  boardLink.removeAttribute('aria-current');
  view.innerHTML = `<div class="review-head"><div><h1>${escapeHtml(screen.title)}</h1><p>${screen.id} · ${sections[screen.section]}</p></div></div>
    <div class="prototype-steps"><button class="tool" type="button" data-back>Back</button><a class="tool" href="${app.boardHash}">View board</a></div>
    <div class="prototype">${phone(entry)}<aside class="prototype-controls" aria-label="Prototype controls">
      <label class="state-picker">Screen state<select id="state-switch">${screen.states.map(item =>
        `<option value="${item.id}" ${item === entry ? 'selected' : ''}>${escapeHtml(item.name)}</option>`).join('')}</select></label>
      ${simulations(screen)}
      <section class="annotation"><h2>Annotations</h2><ul>${entry.notes.map(note => '<li>' + escapeHtml(note) + '</li>').join('')}</ul></section>
      <section class="annotation"><h2>Requirements</h2><p class="frs">${screen.frs.join(' · ')}</p></section>
    </aside></div>`;
  document.querySelector('#state-switch').addEventListener('change', event => go(screen.id + '/' + event.target.value));
  restoreControls(screen, entry);
  startClock(screen, entry);
}
function render() {
  cancelHold();
  cancelAnimationFrame(app.liveFrame);
  cancelAnimationFrame(app.playbackFrame);
  const route = findRoute(location.hash);
  if (route) {
    app.current = route;
    prototype(route.screen, route.entry);
  } else {
    app.current = null;
    const match = location.hash.match(/^#board-([A-F])$/);
    board(match?.[1] || '');
  }
}
function go(target) {
  const previous = app.current;
  if (previous) {
    const path = previous.screen.id + '/' + previous.entry.id;
    if (target === path) return;
    app.trail.push(path);
    if (target.startsWith('C1/') && previous.screen.section === 'B') app.sosReturn = path;
    if (target === 'A6/intro' && previous.screen.section !== 'A') app.origin = path;
    if (target === 'A6/intro' && previous.screen.section === 'A' && previous.screen.id !== 'A6') app.origin = null;
    if (path === 'D5/passenger' && target === 'D5/updated') app.dispute = 'passenger';
    if (['D5/wrong', 'D5/failed'].includes(path) && target === 'D5/updated') {
      app.dispute = 'wrong';
      app.score = app.incident === 'away' ? 94 : 97;
    }
  }
  location.hash = '#p-' + target.replace('/', '-');
}
function back() {
  const previous = app.trail.pop();
  location.hash = previous ? '#p-' + previous.replace('/', '-') : app.boardHash;
}
window.addEventListener('hashchange', () => {
  render();
  window.scrollTo(0, 0);
});
function controlKey(control) {
  const key = control.dataset.setting;
  return ['sensitivity', 'alertSound', 'alertVibration'].includes(key) ? app.category + '/' + key : key;
}
function restoreControls(screen, entry) {
  view.querySelectorAll('[data-setting]').forEach(control => {
    const value = settings.get(controlKey(control));
    if (value === undefined) return;
    if (control.type === 'checkbox') control.checked = value;
    if (control.dataset.choice) control.setAttribute('aria-pressed', String(control.dataset.choice === value));
  });
  if (screen.id === 'A6' && app.origin) {
    const headerBack = view.querySelector('.phone-head [data-go]');
    if (headerBack) headerBack.dataset.go = app.origin;
    const continueButton = view.querySelector('[data-go="A7/empty"]');
    if (continueButton) continueButton.dataset.go = app.origin;
    const redundantBack = view.querySelector('.center [data-go="B1/ready"]');
    if (redundantBack && entry.id === 'good') redundantBack.remove();
  }
  if (screen.id === 'D5' && entry.id === 'reason' && app.incident === 'away') {
    view.querySelector('.alert-evidence h1').textContent = 'Looked away at 17:17';
    view.querySelector('.alert-evidence p').textContent = 'You looked away for 3 seconds. The short alarm sounded.';
  }
  if (screen.id === 'D5' && entry.id === 'updated') {
    if (app.dispute === 'passenger') {
      view.querySelector('.inline-metric').outerHTML = '<p>This trip is now marked as a passenger trip.</p>';
    } else if (app.dispute === 'wrong') {
      view.querySelector('.inline-metric strong').textContent = app.score;
    }
  }
  if (screen.id === 'D2' && entry.id === 'scored' && app.dispute === 'passenger') {
    view.querySelector('.recap .score-ring').outerHTML = '<p>Passenger trip · Left out of your driving score</p>';
  } else if (screen.id === 'D2' && entry.id === 'scored' && app.score !== 91) {
    view.querySelector('.score-ring').outerHTML = scoreRing(app.score);
  }
  if (screen.id === 'E4' && entry.id === 'category') {
    view.querySelector('.card h1').textContent = app.category;
  }
  if (screen.id === 'E5' && entry.id === 'default' && settings.get('crash') === false) {
    const control = view.querySelector('[data-go="E5/crash-off"]');
    control.querySelector('small').textContent = 'Off';
    control.removeAttribute('data-go');
    control.dataset.crashOn = '';
  }
  if (screen.id === 'E6' && entry.id === 'list' && settings.get('monaRemoved')) {
    view.querySelector('[data-go="E6/edit"]')?.remove();
  }
  if (screen.id === 'E8' && entry.id === 'list' && settings.get('monaRevoked')) {
    const registration = view.querySelector('[data-go="E8/revoke"]');
    registration?.replaceWith(document.createRange().createContextualFragment(row('No active app registrations')));
  }
  if (screen.id === 'F7' && entry.id === 'default' && settings.get('pushOff')) {
    const control = view.querySelector('[data-go="F7/opt-out"]');
    control.querySelector('small').textContent = 'Off';
    control.removeAttribute('data-go');
    control.dataset.pushOn = '';
  }
}
function startClock(screen, entry) {
  const ring = view.querySelector('[data-count]');
  if (!ring) return;
  const destination = view.querySelector('[data-count-next]')?.dataset.countNext;
  const duration = screen.id === 'C1' && entry.id !== 'manual' ?
    Number.parseInt(settings.get('countdown') || ring.dataset.count, 10) : Number(ring.dataset.count);
  const digit = ring.querySelector('span');
  const started = performance.now();
  let previous;
  function tick(now) {
    const remaining = Math.max(0, duration - (now - started) / 1000);
    ring.style.setProperty('--elapsed', 1 - remaining / duration);
    const seconds = Math.ceil(remaining);
    if (seconds !== previous) {
      digit.textContent = seconds;
      ring.setAttribute('aria-label', seconds + ' seconds remaining');
      previous = seconds;
    }
    if (remaining > 0) app.liveFrame = requestAnimationFrame(tick);
    else if (destination) go(destination);
    else if (screen.id === 'A5') go('A5/expired');
  }
  tick(started);
}
let holding;
function cancelHold() {
  cancelAnimationFrame(app.holdFrame);
  if (holding) {
    holding.style.removeProperty('--held');
    holding.style.removeProperty('--hold-progress');
  }
  holding = null;
}
function beginHold(button) {
  if (holding) return;
  holding = button;
  const started = performance.now();
  function tick(now) {
    const elapsed = Math.min(1, (now - started) / 2000);
    button.style.setProperty('--held', (elapsed * 100) + '%');
    button.style.setProperty('--hold-progress', elapsed);
    if (elapsed < 1) app.holdFrame = requestAnimationFrame(tick);
    else {
      cancelHold();
      go(button.dataset.go);
    }
  }
  app.holdFrame = requestAnimationFrame(tick);
}
view.addEventListener('pointerdown', event => {
  const button = event.target.closest('[data-hold]');
  if (button && event.button === 0) {
    button.setPointerCapture(event.pointerId);
    beginHold(button);
  }
});
for (const event of ['pointerup', 'pointercancel', 'lostpointercapture', 'focusout']) view.addEventListener(event, cancelHold);
window.addEventListener('blur', cancelHold);
view.addEventListener('keydown', event => {
  if (event.target.matches('[data-hold]') && [' ', 'Enter'].includes(event.key)) {
    event.preventDefault();
    if (!event.repeat) beginHold(event.target);
  }
});
view.addEventListener('keyup', event => {
  if (event.target.matches('[data-hold]') && [' ', 'Enter'].includes(event.key)) cancelHold();
});
view.addEventListener('input', event => {
  if (event.target.matches('[data-scrub]')) {
    const x = 16 + 320 * Number(event.target.value) / 46;
    view.querySelector('.cursor')?.setAttribute('d', `M${x} 8v100`);
    const minutes = 13 + Number(event.target.value);
    event.target.setAttribute('aria-valuetext', '17:' + String(minutes).padStart(2, '0'));
  }
  if (event.target.matches('[data-clip-range]')) event.target.setAttribute('aria-valuetext', event.target.value + ' seconds from impact');
  if (event.target.matches('input[data-setting]:checked, input[data-setting]:not(:checked)') && event.target.dataset.setting) {
    settings.set(controlKey(event.target), event.target.checked);
  }
});
function playClip(button) {
  const range = view.querySelector('[data-clip-range]');
  if (button.dataset.play === 'on') {
    cancelAnimationFrame(app.playbackFrame);
    button.dataset.play = '';
    button.innerHTML = icon('play') + ' Play clip';
    return;
  }
  button.dataset.play = 'on';
  button.innerHTML = icon('pause') + ' Pause clip';
  const start = performance.now();
  const from = Number(range.value) >= 10 ? -15 : Number(range.value);
  function tick(now) {
    range.value = Math.min(10, from + Math.floor((now - start) / 1000));
    range.dispatchEvent(new Event('input', { bubbles: true }));
    if (Number(range.value) < 10) app.playbackFrame = requestAnimationFrame(tick);
    else playClip(button);
  }
  app.playbackFrame = requestAnimationFrame(tick);
}
view.addEventListener('click', event => {
  const control = event.target.closest('button');
  if (!control || !app.current) return;
  if (control.matches('[data-back]')) return back();
  if (control.matches('[data-hold]')) return;
  if (control.matches('[data-play]')) return playClip(control);
  if (control.dataset.choice) {
    const { choice, setting } = control.dataset;
    control.closest('fieldset').querySelectorAll('button').forEach(button =>
      button.setAttribute('aria-pressed', String(button === control)));
    if (setting) settings.set(controlKey(control), choice);
    if (setting === 'theme') setTheme(choice.toLowerCase());
    return;
  }
  const feedback = [['dial', 'dial'], ['maps', 'map'], ['share', 'share'], ['test-alert', 'alert']]
    .find(([attribute]) => control.hasAttribute('data-' + attribute));
  if (feedback) {
    view.querySelector('[data-' + feedback[1] + '-feedback]').hidden = false;
    return;
  }
  if (control.matches('[data-delete-heart]')) {
    if (control.dataset.deleteHeart !== 'confirm') {
      control.dataset.deleteHeart = 'confirm';
      control.textContent = 'Confirm heart-rate deletion';
    } else {
      view.querySelector('[data-heart-feedback]').hidden = false;
      control.disabled = true;
    }
    return;
  }
  let target = control.dataset.go;
  if (control.matches('[data-crash-on]')) {
    settings.set('crash', true);
    return render();
  }
  if (control.matches('[data-push-on]')) {
    settings.set('pushOff', false);
    return render();
  }
  if (!target) return;
  if (control.dataset.incident) app.incident = control.dataset.incident;
  if (target === 'E4/category') app.category = control.querySelector('span').firstChild.textContent;
  if (control.matches('[data-contact-save]')) {
    const number = view.querySelector('input[type=tel]').value.replace(/[\s-]/g, '');
    if (!/^(?:\+20|0)1[0125]\d{8}$/.test(number)) {
      if (app.current.entry.id === 'invalid') view.querySelector('input[type=tel]').focus();
      return go('A7/invalid');
    }
  }
  if (control.matches('[data-cancel-sos]')) target = app.sosReturn;
  if (control.matches('[data-crash-off]')) settings.set('crash', false);
  if (app.current.entry.id === 'remove' && target === 'E6/list' && control.matches('.primary')) settings.set('monaRemoved', true);
  if (app.current.entry.id === 'revoke' && target === 'E8/list' && control.matches('.primary')) settings.set('monaRevoked', true);
  if (app.current.entry.id === 'opt-out' && target === 'F5/empty') settings.set('pushOff', true);
  if (app.current.screen.id === 'E7' && app.current.entry.id === 'delete' && target === 'A2/default') {
    settings.clear();
    app.score = 91;
    app.dispute = '';
    app.signedInContact = false;
    setTheme('dark');
  }
  if (target === 'F5/empty' && app.current.screen.id === 'F3') app.signedInContact = true;
  if (app.current.screen.id === 'F4') {
    app.fromPush = true;
    if (app.signedInContact) target = 'F5/list';
  }
  if (app.current.screen.id === 'F2' && target === 'F3/default' && app.fromPush) {
    target = app.signedInContact ? 'F5/list' : target;
    app.fromPush = false;
  }
  go(target);
});
render();
