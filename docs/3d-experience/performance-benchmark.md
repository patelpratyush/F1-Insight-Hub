# 3D performance: what was measured, and what still needs a real GPU

**No frame rate has been verified.** Everything below ran in a container that draws in software. Triangles, draw calls, script time
and memory carry over to a real computer; frames a second don't. The goals, 60 on a desktop and 30 on a phone, are **open** until
someone runs the steps [further down](#on-your-own-devices).

## Results without a GPU

30 December 2026, production build, Chromium with SwiftShader, 800 x 600. "Code" is the median time our own script takes per frame;
at 60 frames a second there are 16.7 ms for everything.

| Scene | Low: draws / triangles / code | Medium | High |
|---|---|---|---|
| Garage car | 66 / 37k / 1.2 ms | 138 / 170k / 2.0 ms | 215 / 543k / 3.4 ms |
| Car taken apart | 83 / 192k / 1.3 ms | 165 / 383k / 2.0 ms | 252 / 575k / 3.4 ms |
| Replay, one car | 88 / 119k / 1.9 ms | 160 / 277k / 2.9 ms | 160 / 482k / 2.5 ms |
| Replay with ghost | 207 / 192k / 4.4 ms | 279 / 350k / 6.2 ms | 293 / 657k / 5.5 ms |
| Replay, split screen | 259 / 299k / 3.8 ms | 563 / 884k / 6.5 ms | 596 / 1,688k / 4.6 ms |
| Prediction grid, 22 cars | 21 / 258k / 0.9 ms | 21 / 258k / 1.0 ms | 21 / 258k / 0.9 ms |
| Pit stop | 121 / 52k / 1.5 ms | 215 / 230k / 1.9 ms | 247 / 509k / 3.1 ms |

- First 3D picture 0.4 to 1.2 s after opening, with files from the same machine. JavaScript memory 18 to 45 MB.
- Moving between pages: about 50 to 190 ms.
- Opening and closing 3D views again and again leaves no graphics memory behind (`e2e-outage/leaks.spec.ts`).
- Firefox 162 and WebKitGTK 2.52 draw every scene without errors, also in software. **WebKitGTK is not Safari**, and neither an iPhone nor
  an Android phone has been tried.

**What to expect:** script time leaves plenty of room. If something is slow on a real device it will be the graphics card, most likely the
split screen on High. The app then lowers the resolution, and after that the quality, by itself.

## The panel

Add `?perf=1` to any page with a 3D view; `?perf=0` turns it off. It lasts for that tab. It shows frames a second with the slowest 1%,
frame times, script time, GPU time where the browser gives it, draw calls, triangles, memory, download and start times, the
quality level and the graphics card. "Copy as JSON" copies everything. Nothing is sent anywhere.

## On your own devices

### A computer (15 minutes)

```bash
pnpm install && set -a && . ./.env && set +a
pnpm --filter @f1/web exec playwright install chromium
pnpm --filter @f1/web build && pnpm --filter @f1/web start      # leave it running; no API needed
```

In a second terminal. Plug the laptop in, close other programs, and don't cover the window:

```bash
pnpm --filter @f1/web bench --out bench-auto.json                       # the quality a visitor would get
pnpm --filter @f1/web bench --quality high --out bench-high.json
```

The first line printed names the graphics card. If it says **SwiftShader**, the test drew in software and doesn't count.

| Reading | Good | Look into it |
|---|---|---|
| `fps avg` | 55 or more | Under 45 |
| `fps 1% low` | 40 or more | Under 25: visible stutter |
| `code ms` | Under 8 | Over 12 |
| `gpu ms` | Under 12 | Over 16: lower that quality level |

A 13-inch MacBook Pro from 2019 has Intel graphics, so the app picks **Medium** there. If Medium holds 60, try High.

### Safari

The benchmark can't drive Safari. Open `/garage?perf=1` and `/replay/2026/23?session=Q&perf=1` by hand, press Play, wait ten seconds,
press "Start again", wait ten more, read the panel. Check that it says GPU time is "not reported" rather than showing nonsense, and that
full screen works.

### A phone

Use the live site, or `http://<your computer>:3000` on the same Wi-Fi. Then, with `?perf=1`:

1. `/garage`: turn the car with a finger, pinch to zoom, take it apart.
2. `/replay/2026/23?session=Q`: play a whole lap, change cameras, turn the phone sideways.
3. Leave the replay running for five minutes: does it get slower or hot?
4. Switch to another app and back: the picture must return.

Good is 30 or more on average and no reload of the page.

### Write it down

| Date | Device, graphics | Browser | Quality chosen | Scene | fps avg | fps 1% low | Notes |
|---|---|---|---|---|---|---|---|
| | | | | | | | |
