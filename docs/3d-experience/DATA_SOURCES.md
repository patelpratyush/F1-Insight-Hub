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

- **OpenF1** (https://openf1.org): telemetry, positions, laps, stints. CC BY-NC-SA 4.0; 3 requests a second, 30 a minute.
- **Jolpica** (https://github.com/jolpica/jolpica-f1): calendar, results, standings. CC BY-NC-SA 4.0; 4 a second, 500 an hour.
- **Open-Meteo** (https://open-meteo.com): weather. CC BY 4.0; the free service is for non-commercial use.
- **News**: headline, short excerpt and a link, from the publishers' feeds. Never saved with the site.
- **Turn numbers and scenery** (`f1_core/telemetry/turns.py`, `apps/web/src/three/circuit`): written for this project. Where a circuit has no table, corners are
  counted from the line and called estimates.
- **Car model**: "F1 2022 concept car" by The_3D_Dude, CC BY 4.0, changed. Credit in the garage and in `apps/web/public/models/CREDITS.md`.
- **Team colours**: the API's own table.
- **Race lengths** (`f1_core/tracks.py`): usual scheduled laps per circuit, used as a starting value. A race that was cut
  short had fewer.

**Together these mean non-commercial use only**, for the site and for the saved data. Credits are on `/about`, and
`apps/web/public/saved/NOTICE.txt` goes with the files.

## Saved data

`apps/web/public/saved/` holds the API's own public answers, taken on the date in its `index.json`. They are used when the API can't be
reached, under a line that gives that date. Three qualifying sessions have full telemetry: Japan 2025, Monaco 2026, Abu Dhabi 2026.
Predictions there were worked out after the race, with what was known before it, and the page says so.

## Whose lap is it?

Car numbers change hands: Verstappen drove 1 in 2025, Norris in 2026. Laps are credited from the entry list of that very session.
Files processed before 30 December 2026 used today's numbers and have to be done again
([how](../deployment/scheduled-jobs.md#repairing-2025)).

## Garage text

Headline figures only, from Formula 1's and the FIA's public explainers of the 2026 rules:
[aerodynamics](https://www.formula1.com/en/latest/article/2026-regulations-explained-all-you-need-to-know-about-f1s-new-aerodynamics.7IAt0auc32UkCEFE5ypkTB),
[power units](https://www.formula1.com/en/latest/article/2026-power-unit-regulations-explained.7IAt0auc32UkCEFE5ypkTB),
[FIA overview](https://api.fia.com/news/f1s-new-era-everything-you-need-know-about-how-fia-making-formula-1-more-competitive-more).
The airflow view is a drawing of the usual flow structures. It is not a flow simulation, and it says so.
