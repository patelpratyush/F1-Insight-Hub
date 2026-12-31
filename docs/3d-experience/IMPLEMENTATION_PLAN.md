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
- [x] **9 Hosting**: audit, comparison, $0 architecture, move and recovery tools, jobs in GitHub Actions ([deployment docs](../deployment/production-deployment.md))
- [x] **10 Outages**: public answers saved with the site; every page works without the API, and says so
- [x] **11 Known issues**: street circuits, official corner numbers, equal strategies, pit loss from real stops, laps credited to the right driver
- [x] **12 Diagnostics**: `?perf=1` panel and `pnpm --filter @f1/web bench` ([results](performance-benchmark.md))
- [x] **13 Browsers**: Chromium, Firefox and WebKitGTK, software drawing
- [ ] **On real devices**: frame rates with a GPU, Safari, a phone, a screen reader ([how](performance-benchmark.md#on-your-own-devices))
- [ ] **Going live**: needs your accounts ([checklist](../deployment/production-deployment.md))

## Decisions

| Decision | Why |
|---|---|
| One generic 2022-style car for every team and season | No freely licensed, accurate car exists per team. Said on the page |
| Liveries in a shader, not textures | Any team colour works, nothing to download, no copied artwork |
| Still pictures on the home page | The look without about 300 KB of 3D code |
| Circuits rebuilt from laps | Works for every session since 2023 with no licensed maps |
| Free hosting, with saved data as the safety net | A portfolio site has to open on any day ([why](../deployment/free-architecture.md)) |
| No changes to the published model, and no database migration | New views re-run stored inputs |
| Failed refreshes keep the last good page | An API outage used to replace the home page with an empty one within a minute |

## Test results

On 2026-12-30:

| Check | Result |
|---|---|
| Python lint, format, strict types | Pass |
| `packages/core-py` | 331 passed, 98.8% coverage |
| API | 278 passed |
| Worker and database | 252 passed |
| Web, UI and contract unit tests | 401, 5 and 1 passed |
| End to end, production build, seeded database | 56 passed |
| End to end with no API at all, and a check for leaked secrets | 24 passed; again with the clock in January 2027 |
| API contract drift | None |
| 14 pages at 9 sizes, in three browser engines | 378 of 378 without errors or sideways scrolling. WebKitGTK can't go narrower than 447 px |
| Both container images | Built and run |

The signed-in accessibility test used to time out now and then. The cause was real: the sign-up form could be sent before the page
was ready, which put the password in the address, and test runs shared one rate limit. Both are fixed; no timeout was raised.

## Performance

[performance-benchmark.md](performance-benchmark.md). No frame rate has been measured on a real GPU.

## Limits

- Live timing needs an always-on server, so the free set-up has none.
- Moving wings are shown in the garage only. The feed used here has no flap signal, so the replay doesn't guess one.
- The strategy model has no traffic, rivals or positions.
- "Why" and simulation playback work for runs made by the current model version only.
- The pit crew isn't drawn, and the standing time is a typical value.
- Buildings, barriers and trees beside a circuit are drawn, not surveyed.
- Laps in a tunnel or a tall street can have gaps in the position feed; the replay marks them.

## Would need other data

Official circuit surveys, tyre temperatures, fuel load, brake pressure, steering angle, and per-team car shapes.
