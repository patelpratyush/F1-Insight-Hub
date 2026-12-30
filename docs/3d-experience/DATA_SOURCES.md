# Data: what is measured, worked out and drawn

The rule: nothing on screen is invented. Every value is one of four kinds, and the app says which.

| Kind | What | Where from |
|---|---|---|
| **Measured** | Speed, throttle, brake on/off, gear, engine speed, x/y/z position, lap and sector times, tyre compound | OpenF1, about four samples a second |
| **Worked out** | Circuit shape, height, corners; distance round the lap; gaps; braking and throttle points | From the measured values, in `f1_core.telemetry` |
| **Estimated** | Front wheel angle, body roll and pitch, wheel spin | From the road's curve and the change in speed; for the picture only, never shown as a number |
| **Drawn** | Road width, kerbs, barriers, grass, signs, shift light range, car shape, pit crew equipment | The same everywhere; labelled in the replay under "What is real here?" |

Not shown, because no source has it: tyre temperature, fuel load, downforce, brake pressure, steering angle, suspension travel.

## Precision

- Samples are about 0.27 s apart. At 300 km/h that is 22 m, so braking points are shown with their own resolution.
- Brake is on or off in the feed. It stays that way; there is no brake pressure trace.
- Sideways position is good to a metre or two. By default two cars are drawn side by side so both can be seen; "As measured"
  is available with a warning not to read racing lines into it.
- Some laps start a few metres from the line in the feed. The page says so when it affects a pair.
- Telemetry starts in 2023.

## Sources

- **OpenF1** (https://openf1.org): telemetry, positions, stints. Check its current terms before any commercial use.
- **Jolpica** (https://github.com/jolpica/jolpica-f1): calendar, results, standings.
- **Team colours**: the API's own table.
- **Race lengths** (`f1_core/tracks.py`): usual scheduled laps per circuit, used as a starting value. A race that was cut
  short had fewer.

## Garage text

Headline figures only, from Formula 1's and the FIA's public explainers of the 2026 rules:
[aerodynamics](https://www.formula1.com/en/latest/article/2026-regulations-explained-all-you-need-to-know-about-f1s-new-aerodynamics.7IAt0auc32UkCEFE5ypkTB),
[power units](https://www.formula1.com/en/latest/article/2026-power-unit-regulations-explained.7IAt0auc32UkCEFE5ypkTB),
[FIA overview](https://api.fia.com/news/f1s-new-era-everything-you-need-know-about-how-fia-making-formula-1-more-competitive-more).
The airflow view is a drawing of the usual flow structures. It is not a flow simulation, and it says so.
