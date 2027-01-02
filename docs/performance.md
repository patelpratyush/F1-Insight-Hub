# How fast the home page is

Measured 2027-01-01 and 02 on one machine, both versions in turns, production builds on saved data. First number: median, second: 95th percentile.

## Phone

| | Goal | Before | After |
|---|---|---:|---:|
| Largest paint (LCP), phone really slowed down ¹ | under 2 s | 0.81 / 0.84 s | 0.83 / 0.87 s |
| Largest paint, Lighthouse's calculation ² | under 2 s | 2.58 / 3.03 s | 2.49 / 3.08 s |
| Reaction to a tap (INP) ¹ | under 200 ms | 96 / 183 ms | 144 / 166 ms |
| Layout shift (CLS) ² | under 0.1 | 0.010 | 0.010 |
| Lighthouse score ² | 90 | 95 (worst 5%: 93) | 96 (93) |
| Requests ¹ | | 46 / 47 | **19 / 19** |
| Downloaded ² | | 378 KB | **319 KB** |

## Desktop

| | Goal | Before | After |
|---|---|---:|---:|
| Largest paint, Lighthouse ² | under 2 s | 0.64 / 0.69 s | 0.65 / 0.68 s |
| Reaction to a click or key ¹ | under 200 ms | 40 / 95 ms | 48 / 91 ms |
| Layout shift, Lighthouse ² | under 0.1 | 0.029 | 0.029 |
| Lighthouse score ² | 95 | 100 | 100 |
| Downloaded ² | | 410 KB | **297 KB** |

¹ 7 runs each in Chromium. Phone: 1.6 Mbit/s, 150 ms delay, processor 4 times slower. Desktop: 10 Mbit/s, 40 ms. It leaves out the time to
set up an encrypted connection, some 0.3 to 0.5 s on a slow phone network. ² 15 runs each, Lighthouse 12 with its standard settings.

Times differ by no more than chance. What clearly changed is how much is loaded, and how hard the server works.

## What was changed

- **Links load the next page when they are pointed at, focused or touched** (`components/link.tsx`), not when they come into view. Scrolling through the home
  page used to make 51 to 54 such requests, each 6 to 11 ms of processor time on the server; now none. The page itself takes 3 ms.
- **Search loads on the first Ctrl+K or ⌘K**: 32 KB less script on every page. Letters typed while it loads are kept.
- **Car pictures have a phone size**: 33 to 22 KB each.
- **The request filter** (`proxy.ts`) no longer runs for pictures, 3D models and saved files.

Tried and dropped: styles inside the page. It saves a round trip but makes the page 44 KB instead of 8.

## How CI measures

Lighthouse really slows the connection and the processor down (`throttlingMethod: devtools` in `lighthouserc.json`). Its usual way is to load the page at full speed and
calculate the rest. It then counts every file that had arrived before the first paint, needed or not. Here everything arrives within 0.2 s, so a few milliseconds decided
whether pictures and fonts counted.

Both ways on six of GitHub's machines, 30 runs each, 2027-01-01. The page as it is, and made worse on purpose:

| | Calculated: median (lowest to highest) | Check fails ¹ | Really slowed down | Check fails ¹ |
|---|---|---|---|---|
| As it is | 2.84 s (2.13 to 3.61) | 51% | 1.59 s (1.56 to 1.63) | 0% |
| Server answers 1.5 s later | 2.81 s (1.98 to 2.97) | 51%: not noticed | 2.54 s (2.49 to 2.57) | 100% |
| 150 KB more styles | 3.54 s (2.17 to 3.69) | 90% | 2.98 s (2.95 to 3.04) | 100% |
| 300 KB more script, not waited for | 4.29 s (3.91 to 4.44) | 100% | 1.61 s (1.57 to 1.65) | 100%, by size |

¹ Largest paint, best of three runs. Calculated against the old limit of 2.5 s, slowed down against the new one of 2.0 s.

**How small a slowdown does it notice?** The same again with smaller steps, 18 runs each:

| | Calculated, median | Really slowed down: median (lowest to highest) |
|---|---|---|
| As it is | 2.82 s | 1.58 s (1.54 to 1.63) |
| 20, 40, 80 KB more styles | 2.89, 2.79, 2.98 s | 1.63, 1.74, 1.95 s |
| Server 0.3, 0.6, 1.0 s slower | 2.65, 2.76, 2.58 s | 1.59, 1.64, 2.03 s (2.00 to 2.08) |

The new way puts them in the right order, the old one doesn't. The limit of 2.0 s is passed from about 90 KB more styles or one second more at the server; more than 30 KB of
anything is noticed by size. **Not noticed by either: a server 0.3 to 0.6 s slower.** The delay of the slow connection, 0.56 s, covers it. CI couldn't tell anyway, as it has no
database or API behind the page: how fast production answers is looked at in production.

The first of the three runs is often slower (2.15 s once), because the server has just started. That is why the best of three counts, as before.

**Limits:** largest paint 2.0 s (was 2.5 s, which the steady value would reach only after getting much worse), performance 0.9 and accessibility 0.95 as before. New: at most 170 KB of script (now 151) and 350 KB in
all (now 319), because script that nothing waits for doesn't show in the times.

On a slow computer the score can be under 0.9 without anything being wrong, as the processor is slowed down four times from where it is.

What is left is mostly React and Next.js, about 130 of 151 KB of script.
