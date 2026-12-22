import { readFileSync } from 'node:fs';
import { createContext, runInContext } from 'node:vm';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const headings = 'ABCDEF';
const sourceFiles = ['components.js', ...Array.from(headings.toLowerCase(), section => `screens-${section}.js`)];
const context = createContext({});
for (const file of sourceFiles) runInContext(read(file), context, { filename: file });
const { registry, smsExamples } = runInContext('({ registry, smsExamples })', context);
const checklist = read('SCREENS.md');
const lines = checklist.split(/\r?\n/).filter(line => /^[A-F]\d+\s*\|/.test(line));
const errors = [];
const ids = new Set();
const targets = new Set();
const coverage = new Set();
const listedRequirements = new Set(checklist.match(/\bFR-[A-Z]+-\d+\b/g));
const normalize = value => value.toLowerCase().replace(/[’‘]/g, "'").trim();
let stateCount = 0;
let links = 0;
for (const screen of registry) {
  if (ids.has(screen.id)) errors.push(`Duplicate screen ${screen.id}`);
  ids.add(screen.id);
  if (screen.section !== screen.id[0]) errors.push(`Wrong section for ${screen.id}`);
  for (const fr of screen.frs || []) {
    coverage.add(fr);
    if (!listedRequirements.has(fr)) errors.push(`Unknown requirement ${fr} on ${screen.id}`);
  }
  for (const entry of screen.states) {
    const target = `${screen.id}/${entry.id}`;
    if (targets.has(target)) errors.push(`Duplicate state ${target}`);
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(entry.id)) errors.push(`Invalid state slug ${target}`);
    targets.add(target);
    stateCount++;
  }
}
for (const line of lines) {
  const [id, title, names, requirements] = line.split('|').map(part => part.trim());
  const screen = registry.find(item => item.id === id);
  if (!screen) {
    errors.push(`Missing screen ${id}`);
    continue;
  }
  if (normalize(title) !== normalize(screen.title)) errors.push(`Wrong title for ${id}`);
  const expected = names.split(';').map(normalize);
  if (expected.length !== screen.states.length) errors.push(`Wrong state count for ${id}`);
  expected.forEach((name, index) => {
    if (normalize(screen.states[index]?.name || '') !== name) errors.push(`${id} state ${index + 1} must be “${name}”`);
  });
  for (const fr of requirements.match(/FR-[A-Z]+-\d+/g)) {
    if (!screen.frs.includes(fr)) errors.push(`${id} is missing ${fr}`);
  }
}
for (const id of ids) {
  if (!lines.some(line => line.startsWith(id + ' |'))) errors.push(`Unexpected screen ${id}`);
}
for (const fr of listedRequirements) {
  if (!coverage.has(fr)) errors.push(`No screen covers ${fr}`);
}
function verifyLinks(source, label) {
  const pattern = /(?:data-(?:go|count-next)="|href="#p\/|['"])([A-F]\d+\/[a-z0-9-]+)["']/g;
  for (const [, target] of source.matchAll(pattern)) {
    links++;
    if (!targets.has(target)) errors.push(`${label} links to missing state ${target}`);
  }
}
for (const screen of registry) {
  for (const entry of screen.states) {
    const markup = entry.render ? entry.render() : entry.html;
    if (!markup?.trim() || !entry.notes?.length) errors.push(`Missing content or notes for ${screen.id}/${entry.id}`);
    verifyLinks(markup, `${screen.id}/${entry.id}`);
  }
}
verifyLinks(read('app.js'), 'Prototype controls');
verifyLinks(read('index.html'), 'Page navigation');
const gsmBasic = /^[A-Za-z0-9 @£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ!"#¤%&'()*+,\-./:;<=>?¡ÄÖÑÜ§¿äöñüà]*$/u;
for (const [kind, body] of Object.entries(smsExamples)) {
  if (!gsmBasic.test(body) || body.length > 160) errors.push(`Invalid GSM-7 SMS sample: ${kind}`);
}
if (errors.length) {
  console.error(errors.join('\n'));
  process.exitCode = 1;
} else {
  console.log(`${registry.length} screens, ${stateCount} states, ${coverage.size} requirements, ${links} navigation references, ${Object.keys(smsExamples).length} GSM-7 SMS samples. All checks passed.`);
}
