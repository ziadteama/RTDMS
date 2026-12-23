// ADR-022. Render the approved paths offline with librsvg (rsvg-convert).
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const source = readFileSync(new URL('../docs/wireframes/night-road.svg', import.meta.url), 'utf8');
const mark = source.match(/<g .*?<\/g>/s)[0];
const ink = source.match(/<rect .*?\/>/)[0];
// Shrink the full-bleed mark into Android's central 66 dp safe circle.
const adaptive = `<g transform="translate(54 54) scale(.72) translate(-54 -54)">${mark}</g>`;
for (const [name, size, content] of [
  ['icon', 1024, ink + mark],
  ['android-icon-background', 1024, ink],
  ['android-icon-foreground', 1024, adaptive],
  ['android-icon-monochrome', 1024, adaptive.replaceAll('#63D2C8', 'white')],
  ['splash-icon', 512, mark],
  ['favicon', 48, ink + mark],
]) {
  const path = fileURLToPath(new URL(`../assets/images/${name}.png`, import.meta.url));
  const input = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108">${content}</svg>`;
  execFileSync('rsvg-convert', ['-w', String(size), '-h', String(size), '-o', path], { input });
  console.log('wrote', name);
}
