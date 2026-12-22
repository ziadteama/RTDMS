# Skill sources

Third-party skills copied verbatim (MIT; each folder keeps its upstream `LICENSE`). To update,
re-clone the source repo and copy the folder over.

| Skills | Source | Commit | Copied |
|---|---|---|---|
| `expo-animation`, `expo-design-system`, `expo-ui`, `expo-native-ui`, `expo-router`, `expo-project-structure`, `expo-data-fetching`, `expo-dev-client`, `expo-module` | `github.com/expo/skills` → `plugins/expo/skills/` | `88d9bd7` | 2026-11-20 |
| `gestures`, `review-animations`, `improve-animations`, `apple-design` | `github.com/emilkowalski/skills` → `skills/` | `64eb3de` | 2026-11-20 |
| `react-native-best-practices` | `github.com/callstackincubator/agent-skills` → `skills/` | `59e9d17` | 2026-11-20 |

Deliberately not installed: `animate-expo` (duplicates `expo-animation`), `mobile-native`,
`designed-by-ai/design-mobile-apps` (paid API key), `taste-skill`, `frontend-design` (web).

Earlier skills (`obsidian-*`, `faithful-brief`, `find-skills`, `ponytail`) came from
`Z:\Plegmo\.agents\skills\`.

Branding (added 2026-12-21, read before install; markdown only, no scripts):
- `brand-context`, `brand-strategy`, `brand-positioning`, `brand-voice`, `brand-identity`,
  `brand-guidelines`, `brand-messaging`, `aso` — from `github.com/arnabbagxd/brand-building-skills`
  commit `4a0a8b5` (MIT). Evals folders not copied.
- `svg-logo-designer` — from `github.com/rknall/claude-skills` (`svg-logo-designer/SKILL.md`, HEAD on
  2026-12-21). Render SVGs locally with `rsvg-convert`, not the online converter it mentions.
