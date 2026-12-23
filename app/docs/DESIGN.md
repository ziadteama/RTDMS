# Sahi design system

Read at a glance, in a car, often at night. One token system in [`src/theme/`](../src/theme/);
screens use components, components use tokens. No hex value or font size appears
in a screen file (check: the grep in [VALIDATION.md](VALIDATION.md)).

## Audience

The audience is the driver of a personal car. Fleet managers, OEM engineers, and the team are
not the audience of the main app. See [.cursor/rules/end-user-product.mdc](../../.cursor/rules/end-user-product.mdc).
Anything only engineers or the team need lives in the hidden **Diagnostics** screen (tap version
number 7 times in About, labeled "for the Sahi team") or in team tooling, never in the tabs,
onboarding, or notifications. Every driver-facing screen must pass the audience test: "Would a driver
who has never seen the code know what this is and why they would touch it?"

## Headlights (2026-12-22)

The driver's own car is the face of the app: its headlights are eyes that show what the unit sees.
Two references, combined by the user: Rivian (a drawn vehicle fills the top, rounded cards on black,
big plain words) and Gentler Streak (a path for "your usual", a line that leaves it, sentences before
numbers). Approved design for every 1.0 screen: [`wireframes/`](wireframes/) (owner, 2026-12-23).

![Headlights in the app](screenshots/headlights.png)

- **One bright element**: the car, the path, or a warning panel. Everything else is neutral.
- **Everything sits in a card.** Cards (`radius.lg`) are 4 px apart on ink. Only stack headers and the
  tab bar are on ink and use `onInk`; `text` on ink is unreadable in the light theme.
- **Words before numbers.** Drive says what to do ("Take a break soon"), then why ("You look
  drowsy"). Trips open with a sentence, then the score.

## Color

Fixed light/dark pairs, not Material You: the theme is a setting (dark by default) and warnings must
look the same on every phone. Values live in [`theme/colors.ts`](../src/theme/colors.ts).

| Token | Dark | Light | Use |
|---|---|---|---|
| `background` | `#080C0B` | `#080C0B` | ink behind the cards, both themes |
| `onInk` / `onInkMuted` | `#F2F7F5` / `#B9C6C2` | same | text straight on ink |
| `surface` | `#171E1C` | `#FFFFFF` | cards |
| `surfaceRaised` | `#25302D` | `#EEF1EF` | fields, secondary buttons, selected rows |
| `text` / `textSecondary` | `#F2F7F5` / `#A7B7B2` | `#10201D` / `#52625E` | text on cards |
| `action` / `onAction` | `#F2F7F5` / `#10201D` | `#10201D` / `#FFFFFF` | primary button: inverted neutral |
| `path` | green band, light line | green band, dark line | the drive |

Fusion's `AlertPattern` has two forms. `panel` fills the screen and is identical in both themes;
`alert` is the same scale tuned to be read as text or an icon on a card.

| `AlertPattern` | Alert ladder | `panel` | Car |
|---|---|---|---|
| `none` | normal | none | awake, eyes on the road |
| `short_beep` | short distraction | `#FFD23F` yellow, dark text | looks aside |
| `repeated` | long eye closure | `#FF8A3C` orange, dark text | heavy lids |
| `continuous` | phone, severe distraction | `#CF1F1F` red, white text | looks down at a phone |
| `max` | highest combined risk | `#9C0016` deep red, white text | eyes shut |

Color is never the only signal: the instruction, the car's face, sound and vibration say it too.
`faceFor(state, pattern)` in `components/car.tsx` picks the face. A gray car means no unit.

## Type

Outfit (OFL, bundled in `assets/fonts`), regular and bold. The family name selects the weight, so no
style sets `fontWeight`. Android and iOS embed the files through the `expo-font` plugin (**needs a
new dev build**); the web build loads them in `theme/fonts.web.ts`.

| Token | Size / line | Weight | Use |
|---|---|---|---|
| `state` | 56 / 58 | bold | the instruction while driving |
| `countdown` | 104 / 112 | regular, tabular | SOS |
| `figure` | 52 / 56 | regular, tabular | tiles |
| `metric` | 38 / 42 | regular, tabular | scores, values |
| `title` | 25 / 30 | bold | screen and panel titles |
| `headline` | 18 / 23 | bold | card titles, large buttons |
| `metricSmall` | 20 / 26 | regular, tabular | small values |
| `body` | 15 / 21 | regular | rows, text |
| `label` | 15 / 21 | bold | buttons, field labels |
| `caption` | 13 / 18 | regular | hints, times |

Sizes follow the system font size; the display sizes are capped (`components/text.tsx`) so a
warning still fits the panel.

## Spacing, radius, touch

- Spacing (4-pt grid): `xxs 2 · xs 4 · sm 8 · md 12 · lg 16 · gutter 20 · xl 24 · xxl 32 · xxxl 48`.
  `xs` between cards, `gutter` inside them.
- Radius: `sm 12 · md 16` (fields) `· control 16` (buttons) `· lg 20` (cards) `· full`.
- Touch targets: `min 48`, `large 64` (in-car buttons), `huge 96` ("I'm OK").
- Tab screens end with `insets.bottom + TAB_BAR.space` so the floating bar covers nothing.

## Motion (`theme/tokens.ts` → `motion`)

| Where | What | Reduce motion |
|---|---|---|
| Car's eyes, warning panel | short transition on a state change; text and sound do not wait for it | no movement |
| `max` panel | slow pulse, 700 ms | off |
| Trip card → trip | the path slides from its card into place (`openSpring`) | plain fade |
| Path scrubber | the marker follows the finger and settles on a nearby alert | same |
| Tab marker, segments | slide 250 ms | instant |
| Hold-to-SOS, SOS ring, calibration bar | fill = time passing, linear | **kept**: it is information |

The time fills must pass `reduceMotion: ReduceMotion.Never`. By default Reanimated jumps to the end
when the system setting is on, which would turn "hold 2 seconds for SOS" into a single tap.

## Icons and native controls

SF Symbols / Material Symbols through `expo-symbols` (`components/icon.tsx`); the alert glyphs on
the path are drawn in `components/drive-path.tsx`. No emoji. Switches and sliders are `@expo/ui`.
Two or three short values use `Segmented`; longer lists use `Choice`. Irreversible actions confirm
with the native alert dialog.

The tab bar is our own (`expo-router/ui`), because it must float on ink and leave the screen while
the driving lock is on. `TabList` has to be a **direct child** of `Tabs`: nested in another view,
the tabs draw but do not open anything.

## Layout rules

- Drive, parked: status, one sentence, the car, SOS between Calibrate and Pause, the last drive, two tiles.
- Drive, moving or warning: one panel with the car and the instruction, then hold-to-SOS. The tab
  bar is gone while the driving lock is on (above ~10 km/h, unlock below 7).
- No video while driving; camera video is for calibration only.
- Settings sections: Your Sahi unit, Alerts, Emergency, Privacy and my data, App, About (version tap
  7× opens Diagnostics). No numeric thresholds.
- SOS result text states only what happened: demo, nobody to message, all messages failed, or requested.
- English only on screen (user decision 2026-11-21). Alerts and the SOS countdown are spoken in recorded Egyptian Arabic (ADR-023, 2026-12-23): direct orders, calm, never shouted. Lines: `assets/voice/README.md`.

## Banned

Gradients, glass, glows, emoji, filler stats, marketing copy, decorative color, charts that do not
lead to a decision, text placed straight on ink with card colors.

## App icon and splash

Night Road, in car mint on ink (ADR-016 for the mark, ADR-022 for the colours). In the app it is
`components/night-road.tsx`; every PNG is rendered by `node scripts/render-icons.mjs`
(adaptive foreground, background and monochrome layers, splash, favicon).
