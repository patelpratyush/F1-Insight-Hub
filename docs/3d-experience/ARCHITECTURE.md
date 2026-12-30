# How the 3D experience works

```mermaid
flowchart LR
  OF[OpenF1] --> W[worker: telemetry job]
  W -->|Parquet per lap| S3[(object storage)]
  S3 --> A[api: compare, path, circuit, corners]
  C[f1_core: circuit, corners, race_sim.inspect, strategy.timeline] --- A
  A --> D[useReplayData]
  D --> K[ReplayClock]
  D --> E[ReplayEngine]
  K --> E --> R[three.js scene]
  K --> H[HUD] & M[2D map] & T[charts]
```

All maths about races lives in `packages/core-py` (pure, tested). The browser draws; it does not decide.

## Web layout (`apps/web/src`)

| Folder | Job |
|---|---|
| `three/car` | Load the model, liveries, materials, one car (`CarInstance`: wheels, steering, flap, exploded view) |
| `three/scene` | Canvas with fallbacks, studio light, quality tiers |
| `three/circuit` | Road, kerbs, verge and barriers from a circuit line |
| `three/replay` | Lap data, engine, scene |
| `three/cameras` | Seven camera modes and the rig that moves between them |
| `three/field` | 22 cars in one draw call, for the prediction grid |
| `three/pit` | The pit stop |
| `components/{replay,garage,predictions,strategy}` | Page controls, panels, words |

Three.js loads only when a 3D view opens. The home page uses still pictures and downloads no 3D code.

## One clock

`ReplayClock` is a plain object outside React holding the time in milliseconds. Everything reads it: 3D, map, charts, HUD.
A frame therefore costs no React render; only two small readouts follow it through React. Dragging a chart or the slider
calls `seek`, and all views move together. `time` on the clock is always lap A's.

Between samples, positions use monotone cubic interpolation: it passes through every sample and can't overshoot, so a
stopped car stays stopped and no car goes backwards. Pedals, brake and gear are not smoothed into values the feed never had.

## Comparing two laps

- `delta_s = time_b - time_a`. Positive means A is ahead. This was the API's convention and has not changed.
- **By time**: both cars left the line together, so the space between them is the real gap then.
- **By distance**: both are shown at the same place, each at its own time there, to compare speed and pedals.
- The live gap is measured from position on the circuit. The delta chart goes by distance driven, as before, so the two can
  differ by a few hundredths in the middle of a lap.

## Rebuilding a circuit

`f1_core.telemetry.circuit` averages up to 40 laps (at least 3) into a closed line with a point every 4 m, then smooths it.
Scale is checked against speed integrated over time. Corners are runs of tight curvature turning at least 17 degrees.
They carry the official turn numbers where `telemetry/turns.py` has the circuit; elsewhere they are counted from the start line and
called estimates. The line is where cars drove, not a survey. Height needs files from `v2` on (now `v3`); older ones give a flat
road, and the page says so.

Corner analysis joins linked corners, measures both cars from the top speed before to the top speed after, and marks a corner
unreliable when the position feed froze.

## Predictions

The published model is untouched. `race_sim.inspect` only re-runs it on a run's stored inputs and seed:

- **Simulation playback**: the same 10,000 races, with totals at checkpoints and 60 sample races. The answer says whether it
  matches the stored numbers.
- **What if**: 100 to 10,000 new races with rain or safety car chances changed. Limits are enforced on the server, and the
  page keeps these apart from the published result.
- **Why**: the parts of a car's pace (team, driver, grid) add up exactly because the model adds them. "With an average team"
  and the like are real re-runs with one input swapped, on the same seed.
- **Predicted order**: by average finish, the table's own order. It is not one simulated race; "One simulated race" is.

A run from an older model version gets a 409: the code that made it is gone, and close is not good enough.

## Strategy

`strategy.timeline` gives lap times without the random part: the same lap-time function the simulation uses. Additions are a
tyre wear factor, fuel effect and a safety car lap. At their defaults, old cache keys and results stay the same.
The pit loss starts from real stops at that circuit where enough were made. Two plans that are the same are a tie. What the
model assumes, checked against two seasons: [STRATEGY_MODEL.md](STRATEGY_MODEL.md).

The model has no traffic, no rivals and no position on track. Gaps are between plans, not cars in a race. In the pit stop,
the standing time and the total loss are shown apart; the standing part and the movements are illustrative.

## When things go wrong

| Problem | What the reader gets |
|---|---|
| No WebGL2 | The map, charts and tables; a line saying why there is no 3D |
| Context lost or model fails | A message and "Try again" |
| Circuit can't be rebuilt | The 2D replay and the reason |
| Slow device | Lower resolution, then a lower tier. Never raised again by itself |
| Hidden tab or off screen | Rendering stops |
| Reduced motion | Nothing plays by itself; cameras cut instead of gliding |
| Data service down or slow | Saved answers with their date (`lib/saved-data.ts`); the strategy model runs in the browser. What isn't saved says it is an outage |

## Working without the API

`lib/saved-data.ts` wraps `fetch` on the server and in the browser. It asks the API first. After a timeout or a connection or server error it
looks for a saved answer to exactly that request, and leaves the API alone for 30 seconds. Private requests are never answered from saved
data. Hosting: [free-architecture.md](../deployment/free-architecture.md).

## Measuring

`three/scene/diagnostics.ts` collects frame, script and GPU times when a page is opened with `?perf=1`, and does nothing otherwise.
Results and how to run it: [performance-benchmark.md](performance-benchmark.md).
