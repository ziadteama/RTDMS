---
title: Visual Identity Brief
tags: [brand]
status: draft
created: 2026-12-21
---

# Visual Identity Brief

↑ [[Brand]] | Reads [[Brand Context]], [[Positioning]], [[Voice and Tone]] | Extends `app/docs/DESIGN.md` (tokens in `app/src/theme/`)

## 01 Identity strategy statement
Sahi should look like a premium instrument that was designed by someone who cares about you: night-dark, precise, quiet, with one warm human gesture, the first light of morning. The identity must earn trust before it earns attention, so it uses restraint as its luxury: few shapes, one brand hue, generous space, perfectly aligned numerals. It must never compete with the severity colours that tell a driver something is wrong; brand colour lives in the parked, calm moments, and disappears the moment the car moves.

## 02 Logo direction
**Primary direction:** symbol + wordmark, with the symbol usable alone as the app icon. Geometric, constructed from circles and arcs on a 108-unit grid, one colour, built from constant-width strokes (≈ 8 units) with round caps.
**Character:** awake, calm, trustworthy, with a hint of dawn.
**What to avoid:** car silhouettes, steering wheels, shields, warning triangles, red/amber/green in the mark (reserved for severity), gradients, glow effects, eyeballs with lashes, Arabic calligraphy flourishes, hearts-and-pulse clichés.
**References:** Oura (a single precise ring, calm premium), Calm (soft geometry, warm), Garmin / cockpit instruments (precision). Borrow from Oura the single-ring discipline, from Calm the soft terminals, from Garmin the instrument seriousness. (Further: Headspace's circle for warmth is deliberately *not* followed; too playful.)

### The four concepts
All SVGs: viewBox 0 0 108 108; keep the mark inside the central 66-unit circle (centre 54,54) so it survives any Android mask; monochrome version is the same shapes in one colour on transparent.

**A. Dawn Lid (opening eye + sun).** An almond eye outline (two arcs, width 56, height 30, centred) whose upper lid is open and whose iris is a solid semicircle sun sitting on the lower lid line, flat edge down, radius 11. Stroke 8, round caps. Metaphor: the eye opening as the sun rises; awake. Wordmark pairs well; works as a small icon. Weakness: eye imagery can read as surveillance, so keep it soft, no pupil dot, no lashes.

**B. Horizon Ring (dial + rising dot).** A 300° circular arc, radius 24, stroke 8, gap centred at the top (60° opening), open ends rounded. A solid circle (radius 6) sits in the gap on the arc's path, as if rising over the horizon. Metaphor: the instrument dial and dawn together; also echoes the in-app ProtectionDial, so brand and product share a form. Strongest as an app icon; the most ownable shape. Weakness: ring marks are common (Oura, Fitbit), so the sun-in-the-gap must be exact.

**C. Night Road (S-curve to horizon).** A single stroked "S" made of two 180° arcs (radius 14, stroke 8), whose lower end continues into a short straight horizontal bar (length 20) at the baseline, like the horizon; a small solid circle (radius 5) floats above the S's upper terminal. Metaphor: winding highway toward first light; initial letter of the name. Weakness: letter-S marks are generic unless the horizon bar and sun are kept as the signature.

**D. Ṣād (ص).** A geometric simplification of the Arabic letter ṣād, the first letter of صاحي: a closed oval bowl (width 30, height 20, stroke 8) on the right, joined to a left-flowing tail that sweeps below the baseline in a single arc (radius 28, ending in a round cap). Optionally open the bowl's top-left by 12° to suggest an eye lid lifting. Metaphor: the letter's bowl reads as an eye; the tail as the road. Culturally anchored, distinctive, but needs Arabic-literate review so it doesn't misrepresent the letterform; weakest for non-Arabic readers, so pair with the Latin wordmark.

**Recommendation:** B (Horizon Ring) for the app icon and product; A as the illustrative variant; D reserved for Arabic-language use if the brand ever gets one (assumption — confirm direction with the owner; pick one for the icon before launch).

### Wordmark
"sahi" lowercase in Manrope ExtraBold (800), tracking −2%, tightened. Optionally lift the "i"'s dot as a circle matching the symbol's sun radius, in Dawn Blue (the one colour accent in the wordmark). Never all-caps. Minimum size 16 dp tall (lockup), symbol alone below that.

### Adaptive icon (Android 108 dp)
- **Foreground layer:** the mark in Night/white or Dawn Blue, centred, entirely inside the 66 dp safe circle (21–87 dp). No text.
- **Background layer:** flat Night Ink `#0B0D0F` (no gradient).
- **Monochrome (Android 13 themed icons):** the same mark in a single opaque colour, no hairlines under 6 units, no layers of opacity; fills should survive tinting.
- Test at 48, 32 and 24 px; at 24 px the symbol must still read as "ring with a dot" or equivalent.

## 03 Color palette
### Brand colours
| Name | Dark UI | Light UI | Role |
|---|---|---|---|
| **Night Ink** | `#0B0D0F` | n/a | Canvas; the existing `background`. Icon background. |
| **Dawn Blue** | `#6EA8FF` | `#2F5FD0` | The brand hue. Logo, selected tab, focus ring, links, progress while parked, the ProtectionDial's idle arc. Calm, cool, wakeful. Not on any severity. |
| **Dawn Wash** | `#101A2B` | `#E6EEFC` | Tinted surface for hero cards, onboarding and recap while parked. |
| **Daybreak Sand** | `#EBDDC6` | `#EBDDC6` | The warmth: illustration, onboarding backgrounds, recap highlights. Never near an alert state. |
| Neutrals | existing `surface #14171A`, `text #F1F3F5`, etc. | existing | Unchanged from `colors.ts`. |

Approx. contrast: Dawn Blue `#6EA8FF` on `#0B0D0F` ≈ 8:1; `#2F5FD0` on `#F5F6F7` ≈ 5.5:1; white on `#2F5FD0` ≈ 6:1. Verify with a checker before shipping (assumption — confirm).

### Coexistence with the severity scale
Fixed meanings (dark / light): none `#3FB97A`/`#1C8A52`, short_beep `#E3C14B`/`#8C6F00`, repeated `#F08A3C`/`#B4560C`, continuous `#EF5148`/`#C42B23`, max `#FF2E3A`/`#B0001A`.
1. **Brand blue never carries status.** A blue element never means safe, warning or error.
2. **No brand colour in the Drive screen's state indicator** while moving; the state fills with severity colour only.
3. **Hue separation:** Dawn Blue (~215°) is far from all five severity hues (green 150°, amber 47°, orange 27°, reds 3–355°). Sand is desaturated and light, so it can't be confused with amber; still never used on the Drive tab.
4. **Logo is never red, amber, orange or green.** Even in alert states the logo stays blue/white/ink.
5. **Primary button remains inverted neutral** (DESIGN.md) in the Drive tab; Dawn Blue is used for parked-state primary actions and selection only (assumption — confirm: this amends DESIGN.md's "no brand hue").
6. No gradients (existing ban). Dawn Wash and Sand are flat fills.

Palette type: analogous-neutral with one cool accent and one warm complement.

## 04 Typography
- **Display: Manrope** (free, OFL). Geometric humanist, open apertures, warm yet technical. Use for: driver state word, trip score, headings, wordmark, recap numbers.
- **UI: system font** (Roboto / SF) for controls, lists, SOS, anything safety-critical (familiar, every weight, system scaling).
- Numerals: tabular figures for all live values. Verify Manrope's `tnum` in the bundled build; otherwise numbers stay in the system font (assumption — confirm).

| Role | Face | Size / line | Weight |
|---|---|---|---|
| State word | Manrope | 44 / 52 | 800 |
| Score (recap, parked) | Manrope | 56 / 60 | 700, tabular |
| SOS countdown | System | 120 / 132 | 800, tabular |
| Title | Manrope | 28 / 34 | 700 |
| Headline | Manrope | 20 / 26 | 600 |
| Body | System | 17 / 24 | 400 |
| Label (buttons) | System | 15 / 20 | 600 |
| Caption | System | 13 / 18 | 400 |

Avoid: serifs, condensed or techno/"HUD" fonts, handwriting, ultra-thin weights in the car, Arabic-style display faces in the English UI.

## 05 Imagery and photography
- **Aesthetic:** quiet, real, warm: dusk and dawn light on Egyptian roads (Cairo ring road, Sahel road, desert highway at first light), interior shots in soft low light.
- **Subjects:** the unit on a dashboard; a driver from behind or in profile; a family member glancing at a phone with relief; empty road toward the horizon. Prefer people over technology; hands and light over faces.
- **Treatment:** natural colour, slightly warm shadows, low saturation, film-like grain optional; never neon or blue-tech filters.
- **Avoid:** crash photos, sleeping drivers, scare imagery, stock "driver with glowing face-scan overlay", fake HUD graphics, anyone filmed without consent.

## 06 Iconography and illustration
- **Icons:** outline, 2 dp stroke on a 24 dp grid, rounded caps and joins, 12 dp corner radius for containers; functional, not expressive. One filled variant for the selected tab only. System icons where they exist.
- **Illustration:** monochrome line illustrations of the real unit and the cabin for setup (Build Plan), in Dawn Blue on Dawn Wash or Ink on Sand. No gradients, no characters, no faces. Flat fills allowed, no shadows.
- **Motion:** parked-only. Meeting the unit wakes it with a slow arc draw (400 ms, ease-out); the dial fills, not bounces; recap score counts up (≈ 800 ms) with a single haptic; critically damped springs only (existing `motion` tokens); everything respects reduce motion. Skia/Reanimated; defer Lottie/Rive.

## 07 Design principles
**Calm is the feature.** Premium means fewer, better-placed things. If an element doesn't help the driver know, decide or trust, remove it.

**Colour means something.** Severity colours are sacred and fixed; brand blue is the quiet voice for everything that isn't status.

**Parked is rich, moving is bare.** Above ~10 km/h remove decoration, charts, preview and brand flourish; only state, severity and emergency actions remain.

**Warmth in the details.** Sand tones, soft corners, and a rising-sun motif give wellness-app warmth to an instrument-grade layout.

## 08 What stays restrained while driving
- No brand blue on the Drive state indicator; only severity colours.
- No logo, illustration, animation, gradient, shadow or ornament on the Drive screen beyond the existing state cross-fade (250 ms) and the max-alert pulse.
- No Manrope for SOS; use the system face at maximum size.
- No camera preview, charts, scores or recap; trips and score only when parked.
- Touch targets ≥ 48 dp; 64 dp for in-car actions; 96 dp for "I'm OK".
- Sound and haptics carry the alert, not decoration.

## 09 Brand expressions
- **App / store:** icon B; screenshots on Night Ink with one headline in Manrope per image; Play feature graphic: the ring over a dawn-lit road.
- **Social:** square, Ink background, one line of Manrope, mark in a corner; photography in dusk light; no fear imagery.
- **Website:** dark-first, Dawn Blue accents, large unit photo, "Stay Sahi." hero.
- **Hardware / packaging:** matte black unit, small Ṣād or ring mark, no printed marketing on the unit; box in Ink with Sand inside.
- **Decks:** Ink slides, Sand highlights, tabular numerals; no stock clip-art.
