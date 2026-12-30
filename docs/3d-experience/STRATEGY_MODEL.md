# What the strategy model assumes

The code is in `packages/core-py/src/f1_core/strategy`. The browser has the same model for when the API can't be
reached (`apps/web/src/lib/strategy-model.ts`), and `apps/api/tests/test_saved_data.py` fails if the two drift apart.

## Checked against real races

`apps/worker/scripts/check_strategy_assumptions.py` compares the settings with race laps from OpenF1. Run on
30 December 2026 over the 2025 and 2026 seasons, median over races with the middle half in brackets:

| Setting | Model | Races say | Races | Verdict |
|---|---|---|---|---|
| Saving on a stop behind a safety car | 40% | 39% (14 to 55) | 17 | Kept. The spread is wide: it depends on where the pack is |
| Wear, medium, per lap | 0.045 s | 0.042 s (0.026 to 0.065) | 42 | Kept |
| Wear, soft, per lap | 0.070 s | 0.048 s (0.023 to 0.076) | 20 | Kept for now, see below |
| Wear, hard, per lap | 0.025 s | 0.039 s (0.024 to 0.052) | 33 | Kept for now, see below |
| Medium slower than soft | 0.5 s | 0.13 s (-0.13 to 0.32) | 20 | Kept for now, see below |
| Hard slower than medium | 0.4 s | 0.13 s (-0.09 to 0.28) | 33 | Kept for now, see below |
| Lap to lap variation | 0.25 s | 0.41 s (0.40 to 0.52) | 42 | Kept: the real figure includes traffic and battles, which the model leaves out |
| Pit loss | 21 s everywhere | 18 to 28 s by circuit | 35 of 46 had enough stops | **Changed**: starts from the measured median |

The model's compounds differ more than race laps do. That isn't simply an error in the model. In a race, drivers
nurse soft tyres and push hard ones, and teams only run a compound where it suits the track. Race laps therefore
show tyres as they were managed, and the model describes tyres driven alike. Changing these numbers would change
every published comparison, so it needs its own check of whether the model then picks the plans that won. Until
that is done the numbers stay, and the methodology page tells readers to treat a close call between compounds as
undecided.

## What it leaves out, and which way that leans

| Left out | Effect on an answer |
|---|---|
| Traffic and dirty air | An early stop looks better than it is when it would drop the car into a queue |
| Rivals, so undercut and overcut against a named car | Gaps are between two plans for one car. The lap by lap view shows the undercut in clear air: the time a fresh tyre gains before the other plan stops |
| Two cars pitting together, and queues in the pit lane | A stop behind a safety car looks slightly too cheap |
| Warm-up of new tyres | Hard tyres look slightly too good on their first lap |
| Slow laps behind a safety car | None between plans: every plan loses the same. Race times are too short |
| Red flags, with a free tyre change | Late stops look slightly worse than they are |
| Rain arriving or stopping during a race | A race is wet or dry throughout |

No free source tells us who was held up by whom, so traffic can't be fitted honestly. It is named as missing on the page
instead of being guessed at.

## Results that are too close to call

Plans are compared over the same simulated races. When neither wins clearly the answer is "equivalent", never a
winner by the order they were typed in.

## Wings that open

The garage has a control that opens the rear flap, with text on what it does and how the rules changed for 2026. The replay doesn't move
the flap: the stored telemetry has no wing channel, and OpenF1 stopped giving a usable one for 2026. Showing it
open would be a guess, so the replay says nothing about it.
