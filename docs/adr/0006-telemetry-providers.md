# ADR 0006: OpenF1 for telemetry, Jolpica for results, our own maths

Status: Accepted (2026-12-31).
Context: Could FastF1 improve speed, accuracy or features next to OpenF1 and Jolpica, at $0 a month? The three were compared from their official documentation and on one race, Abu Dhabi 2025.
Decision: Keep OpenF1 for everything measured in a session and Jolpica for results, standings and calendars. Don't add FastF1. Don't add a provider-selection layer: there is no second telemetry source to select.
Consequences: Telemetry has one free source. If OpenF1 disappears, what is stored in R2 stays, and new sessions have results but no traces. The numbers and the reasoning are below.

## The providers

| | OpenF1 | FastF1 3.10.0 | Jolpica |
|---|---|---|---|
| What it is | Web API | Python library that reads Formula 1's own archive | Web API, successor of Ergast |
| Sign-in | None for past sessions | **F1 TV Access subscription** since 3.9.0 for most features | None |
| Limit | 3 requests a second, 30 a minute | Formula 1's and Jolpica's | 4 a second, 500 an hour. Announced to go down |
| Live data | €9.90 a month | With the subscription | No |
| Data since | 2023 | 2018 | 1950 |
| Terms | CC BY-NC-SA 4.0, not commercial | Library MIT. The data is Formula 1's | CC BY-NC-SA 4.0, not commercial |

Formula 1's archive answers 401 without a subscription (tried 2026-12-31). An account shared by a public website isn't what such a subscription is for, so FastF1 can't be a source here even for someone who has one.

## Who does what

| Data | Provider | Kind |
|---|---|---|
| Speed, throttle, brake, revs, gear | OpenF1, 3.7 samples a second | Measured |
| Position and height | OpenF1, 3.8 samples a second | Measured |
| Lap and sector times | OpenF1 | Measured |
| Tyres, pit stops, race control | OpenF1 | Measured |
| Circuit line, corners, hills | Our own, from the positions | Calculated |
| Turn numbers | Our own table, from the published maps | By hand |
| Results, grids, standings, calendar | Jolpica | Official |
| Race forecast | Open-Meteo | Forecast |
| Live timing | None at $0 | |

## Is the data right?

Abu Dhabi 2025, all 20 drivers:

| Check | Result |
|---|---|
| Lap times, OpenF1 against Jolpica | 1,136 of 1,156 equal to the millisecond. The other 20 are all first laps, up to 0.5 s apart |
| Pit stops, OpenF1 against Jolpica | The same 27, within 0.02 s |
| Fastest laps by driver, stored data against Jolpica | 20 of 20, in both races checked |
| Samples more than a second apart | 0.3% |
| Position repeated while moving | 0.03% |
| Speed against position | 0.1 s apart |
| Where the car is at its official sector times | Within 70 ms for 90% of laps |
| Lap length from speed alone | 67 m short of 5,281 m. That is why positions decide where a car is |

FastF1's own samples couldn't be compared, for lack of access.

## FastF1's maths on OpenF1's data

FastF1's `Telemetry` class accepts foreign samples for merging, slicing and distance, if it is given a stand-in for its session object. 169 laps of the same race:

| | Ours (NumPy) | FastF1 |
|---|---|---|
| Time for a lap | 0.27 ms, resampling included | 54 ms, without resampling |
| Lap length, spread between laps | 6.7 m | 8.7 m |
| Installed size | Already there | 357 MB with its dependencies |

The rest needs a session loaded from Formula 1: lap validity, driver ahead, track status, corner positions along the lap. Its corner positions come from MultiViewer and are described as "not highly accurate". Its cache stores Formula 1's answers, not OpenF1's.

## Already independent of the provider

`SessionData` is what the telemetry job needs from a source, and `RawLap` is one lap of samples. From there on everything reads the stored laps: the API, the 3D replay, the corner analysis and the strategy model never see OpenF1. Lap, stop, tyre and result rows name their source. A second source would be one more class, and must not be mixed into a session that another one supplied: the clocks and coordinates differ.

## Sessions OpenF1 hasn't got

Azerbaijan 2025, qualifying, for example: OpenF1 has the entry list, tyres, race control, car data and positions, and no laps (404, tried 2026-12-31). Other free places to get them:

| Source | Has it? | Usable? |
|---|---|---|
| Jolpica | Each driver's best time in Q1, Q2 and Q3 | Already shown as the result. No lap numbers or sectors, so no traces |
| Formula 1's archive, FastF1 | Probably | No: 401 without an F1 TV subscription |
| FIA timing documents (PDF) | Lap times | For people to read. No terms for reuse found |
| [TracingInsights](https://github.com/TracingInsights/2026) | Not checked | Not for now. A volunteer's copy, described as coming from Formula 1's feeds through FastF1, under Apache 2.0. Whether they can license it is unclear, and its clock would have to be matched to OpenF1's |
| Working the laps out from OpenF1's positions | Possible | Not done: times would be estimates next to measured ones |

So such a session is shown as having no lap data, and OpenF1 is asked again once a month for a year.

## When to look again

OpenF1 ends its free tier or stops, FastF1 works without a subscription, or live timing gets a budget.

Sources: [FastF1](https://docs.fastf1.dev/), [its changes](https://docs.fastf1.dev/changelog/index.html), [OpenF1](https://openf1.org/), [Jolpica's limits](https://github.com/jolpica/jolpica-f1/blob/main/docs/rate_limits.md), [Jolpica's terms](https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md).
