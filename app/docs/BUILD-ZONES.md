# Build zones for the 1.0 screens

Design: [wireframes](wireframes/) (approved 2026-12-23), tokens in [DESIGN.md](DESIGN.md).
Routes in `src/app` are thin wrappers and already exist for every screen. Work inside your area.

| Area | Screens | Folder | Strings | Demo data |
|---|---|---|---|---|
| Setup | A1–A9 | `screens/setup` | `i18n/setup.ts` | `demo/setup.ts` |
| Drive | B1–B5, E4 | `screens/drive`, `screens/settings/alerts.tsx` | `i18n/drive.ts` | `demo/drive.ts` |
| SOS | C1–C6, E5 | `screens/sos`, `screens/settings/emergency.tsx` | `i18n/sos.ts` | `demo/sos.ts` |
| Trips | D1–D9 | `screens/trips` | `i18n/trips.ts` | `demo/trips.ts` |
| Settings | E1–E3, E6–E9 | `screens/settings` | `i18n/settings.ts` | `demo/settings.ts` |
| Contact | F1–F7 | `screens/contact` | `i18n/contact.ts` | `demo/contact.ts` |

A screen that renders `UnavailablePage` is a placeholder. Replace it; when none is left, delete the component.

## Shared (change only through the coordinator)

| Need | Use |
|---|---|
| Step or detail page with bottom actions | `GuidedPage` + `Scene` + `TitleCard` (`components/flow`) |
| Drawings and small glyphs | `DashboardUnit`, `PairingLabel`, … `StatusIcon`, `StatusBadge` (`components/illustrations`) |
| Logo | `components/night-road` |
| Cards, rows | `Card`, `CarStage` (`components/panel`), `Section`, `Row`, `KeyValue` (`components/list`) |
| Confirm or choose | `ConfirmSheet`, `ChoiceSheet` (`components/choice-sheet`) |
| Inputs | `Field`, `CodeField` (`components/field`), `Segmented`, `controls` |
| Loading, empty, error | `ContentState` |
| SOS result per contact | `DeliveryRow`; a missing report is `UNKNOWN` |
| Score, progress, storage | `ScoreRing`, `ProgressBar`, `StorageMeter` |
| Car, drive path | `Car` + `faceFor`, `components/drive-path` |

## State

- Settings: `state/settings.ts` (version 4 migration). Role, per-category `alerts`, `gentleStart`, retention, clip limit.
- Storage: `state/db-api.ts` lists every typed read and write; queries through `useDbQuery`. Schema changes are a new entry in `state/schema.ts`.
- Routing: `state/navigation.ts` decides the home screen. An active SOS wins; `sos` and `sos/*` are never behind a guard.
- Secrets: `state/secure.ts` only.
