# 3D experience: status

Last updated 2026-12-30. How it works: [ARCHITECTURE.md](ARCHITECTURE.md). What is real: [DATA_SOURCES.md](DATA_SOURCES.md).

## Phases

- [x] **1 Foundation**: licensed car in four detail levels, code-drawn liveries, quality tiers, fallbacks
- [x] **2 Garage** (`/garage`): 14 parts, seven views, five compounds, light and dark studio, full screen
- [x] **3 Replay** (`/replay`, `/replay/[season]/[round]`): one clock for 3D, map, charts and HUD; seven cameras; 0.1x to 4x; loops
- [x] **4 Comparison**: by time or distance, ghost, split screen, road paint, corner by corner
- [x] **5 Predictions**: 3D grid beside the table, simulation playback, what if, why
- [x] **6 Strategy**: circuit defaults, real strategies, lap by lap timeline, 3D pit stop
- [x] **7 Site**: home page, navigation, outage handling, layout from 375 to 1920 px, accessibility
- [x] **8 Checks and documents**
- [ ] **On real devices**: frame rates on a computer and phone with a GPU, Safari and Firefox, a screen reader

## Decisions

| Decision | Why |
|---|---|
| One generic 2022-style car for every team and season | No freely licensed, accurate car exists per team. Said on the page |
| Liveries in a shader, not textures | Any team colour works, nothing to download, no copied artwork |
| Still pictures on the home page | The look without about 300 KB of 3D code |
| Circuits rebuilt from laps | Works for every session since 2023 with no licensed maps |
| No changes to the published model, and no database migration | New views re-run stored inputs |
| Failed refreshes keep the last good page | An API outage used to replace the home page with an empty one within a minute |

## Test results

| Check | Result |
|---|---|
| Python lint, format, strict types | Pass |
| `packages/core-py` | 307 passed, 99% coverage |
| `apps`, `packages/db-py` | 495 passed |
| Web unit tests | 358 passed |
| End to end, production build, seeded database | 55 passed. After one last strategy fix, the 13 strategy, 3D, replay and prediction tests were run again and passed |
| API contract drift | None |
| 11 pages at 8 widths (375 to 1920 px) | No sideways scrolling |

The signed-in accessibility test timed out once under load and passed in five later runs.

## Performance

Measured in a container **without a GPU**, so there is no frame rate here. The 60 fps desktop and 30 fps mobile goals are
**not verified**. What was measured, per frame at 640 x 480:

| Tier | View | Main thread, median | Draw calls | Triangles |
|---|---|---|---|---|
| Low | Garage | 1.2 ms | 66 | 37 k |
| Low | Replay, two cars | 2.7 ms | 140 | 143 k |
| Medium | Replay, two cars | 5.0 ms | 254 | 338 k |
| High | Replay, two cars | 5.7 ms | 287 | 652 k |
| High | Replay, split screen | 6.2 ms | 580 | 1,687 k |
| Any | 22-car grid | 0.8 ms | 27 to 29 | 258 k |

- Script: about 180 KB on pages without 3D, about 490 KB with it. Three.js loads only when a 3D view opens.
- Car file downloaded: 72 KB (grid) to about 600 KB (high), compressed.
- Layout shift: 0.033 or less on the pages measured.
- 24 car changes in the garage left no extra buffers, textures or programs. Closing a view releases its WebGL context.

## Before this goes live

1. **The data service is down in production.** The API address the live site used answers "Application not found". Redeploy it
   on Railway first; nothing here can work without it.
2. Deploy api and worker before web: the web app uses new endpoints. No migration is needed.
3. Optional: reprocess telemetry (`docs/runbooks/telemetry.md`) to get circuit height. Without it roads are flat.

## Limits

- Grass and barriers surround every circuit, street circuits included. Corner numbers can differ from the official ones.
- Moving wings are shown in the garage only. The feed used here has no flap signal, so the replay doesn't guess one.
- The strategy model has no traffic, rivals or positions. Two identical plans are reported as one beating the other.
- "Why" and simulation playback work for runs made by the current model version only.
- The pit crew isn't drawn, and the standing time is a typical value.

## Would need other data

Official circuit surveys and corner numbers, tyre temperatures, fuel load, brake pressure, steering angle, and per-team car shapes.
