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

## Why Lighthouse says 2.5 s

Lighthouse loads the page without slowing it down and then calculates a slow phone. It counts every file that had arrived before the first paint, needed or
not. Here everything arrives within 0.2 s, so a few milliseconds decide whether pictures and fonts count, and the result jumps between 2.0 and 3.4 s. CI takes the
best of three against 2.5 s. In these runs all three would have been over in 51% of cases before and 6% now. The limit is unchanged.

**On GitHub's machines it is closer.** The 21 values of the seven checks since then: 2.12 to 2.88 s, median 2.58 s, 8 of them under the limit. So about one check in four fails
by chance, and one of the seven did. The page was really there after 0.07 to 0.54 s each time. If a check fails, compare its three values before looking for a cause in the change.

A steadier way would be to let Lighthouse really slow the connection down instead of calculating it: 1.7 to 1.9 s here, with the same limit. That changes how CI measures,
so it is for the owner to decide.

What is left is mostly React and Next.js, about 130 of 151 KB of script.
