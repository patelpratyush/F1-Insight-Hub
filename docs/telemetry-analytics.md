# What else the telemetry could show

Ideas, not plans. What each can be trusted for follows from the measurements in [ADR 0006](adr/0006-telemetry-providers.md):
a sample every 0.24 s, which is 20 m at 300 km/h, and a time in the middle of a lap that is right to about 0.07 s.

**Measured** comes from the timing or the car. **Calculated** follows from it. **Estimated** needs a model, and the page has to say so.

## Already there

| | Kind | Where |
|---|---|---|
| Braking points, and how far off they can be | Calculated | Corner analysis |
| Entry, lowest and exit speed, gear at the slowest point | Calculated | Corner analysis |
| Where the throttle opens, and is fully open | Calculated | Corner analysis |
| Time won and lost in each corner | Calculated | Corner analysis, ghost comparison |
| Racing lines from real positions, a few metres of noise | Measured | 3D replay |
| Sector times and personal bests | Measured | Lap table |

## Worth adding, best first

| | Kind | Why it can be trusted | Limit |
|---|---|---|---|
| Ideal lap: a driver's best three sectors | Calculated | Official sector times | None |
| Consistency: spread of clean laps in a stint | Calculated | Official lap times | Leave out laps behind traffic or a safety car. Needs five laps |
| Mini sectors, about 20 a lap | Calculated | 4 s each against 0.07 s | Call a difference below 0.1 s even |
| Share of the lap at full throttle, braking, coasting | Calculated | Averages hundreds of samples | |
| Gear used along the lap, two drivers | Measured | Gears are whole numbers | Changes are seen up to 0.24 s late |

The first two need no lap traces, so they work for every session with laps.

## Not without a warning

- **Tyre wear.** Lap times mix wear, fuel, traffic and pace management. A fuel-corrected slope for each stint is possible, with its range.
- **Braking earlier or later by a few metres.** Below 20 m the data can't tell.

## Not possible

Brake pressure (the feed has on and off only), tyre temperatures, steering, fuel and battery: no free source has them.
