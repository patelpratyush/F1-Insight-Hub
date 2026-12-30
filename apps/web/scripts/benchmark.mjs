/**
 * Times the 3D scenes in a real browser window, on this machine's own graphics.
 *
 *   pnpm --filter @f1/web build && pnpm --filter @f1/web start      (leave it running)
 *   pnpm --filter @f1/web bench                                     (in a second terminal)
 *
 * Options: --quality auto|low|medium|high|ultra  --seconds 8  --size 1440x900  --browser chromium|firefox|webkit
 *          --url http://localhost:3000  --out results.json  --headless (no window; software drawing, so not a GPU test)
 * The API isn't needed: the replays and the prediction it opens are saved with the site.
 */
import { writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import * as playwright from "@playwright/test";

const { values: o } = parseArgs({
  options: {
    quality: { type: "string", default: "auto" }, seconds: { type: "string", default: "8" }, size: { type: "string", default: "1440x900" },
    browser: { type: "string", default: "chromium" }, url: { type: "string", default: "http://localhost:3000" }, out: { type: "string" },
    headless: { type: "boolean", default: false }, only: { type: "string" },
  },
});
const [width, height] = o.size.split("x").map(Number);
const seconds = Number(o.seconds);

const drag = async (page) => {
  // The garage only draws when something moves, so keep turning the car.
  await page.locator("canvas").first().scrollIntoViewIfNeeded();
  const box = await page.locator("canvas").first().boundingBox();
  const [x, y] = [box.x + box.width * 0.3, box.y + box.height * 0.15]; // clear of the part markers
  await page.mouse.move(x, y);
  await page.mouse.down();
  const end = Date.now() + seconds * 1000;
  for (let i = 0; Date.now() < end; i++) await page.mouse.move(x + 120 * Math.sin(i / 20), y + 25 * Math.sin(i / 33));
  await page.mouse.up();
};
const wait = (page) => page.waitForTimeout(seconds * 1000);
const play = async (page) => {
  const button = page.getByRole("button", { name: "Play", exact: true }).first();
  if (await button.isVisible()) await button.click();
  await wait(page);
};
const second = (page, look) => page.getByRole("region", { name: "3D options" }).getByRole("combobox").nth(4).selectOption(look);
const REPLAY = "/replay/2026/23?session=Q";
const SCENES = [
  { name: "Garage car", path: "/garage", run: drag },
  { name: "Car taken apart", path: "/garage", before: (p) => p.getByRole("button", { name: "Exploded" }).click(), run: drag },
  { name: "Replay, one car", path: REPLAY, before: (p) => second(p, "hidden"), run: play },
  { name: "Replay with ghost", path: REPLAY, before: (p) => second(p, "ghost"), run: play },
  { name: "Replay, split screen", path: REPLAY, before: (p) => p.getByLabel("Split screen").check(), run: play },
  {
    name: "Prediction grid", path: "/predictions/2026/23", opens: (p) => p.getByRole("button", { name: "3D grid" }).click(),
    run: async (p) => {
      const end = Date.now() + seconds * 1000;
      for (let i = 0; Date.now() < end; i++) {
        await p.getByRole("button", { name: ["Front rows", "Whole grid"][i % 2], exact: true }).click();
        await p.waitForTimeout(900);
      }
    },
  },
  {
    name: "Pit stop", path: "/strategy",
    opens: async (p) => {
      await p.getByRole("button", { name: "Run simulation" }).click();
      await p.getByRole("button", { name: "Show the car in 3D" }).click();
    },
    run: async (p) => {
      const end = Date.now() + seconds * 1000;
      while (Date.now() < end) {
        await p.getByRole("button", { name: /^Lap \d+: / }).first().click(); // plays the stop
        await p.waitForTimeout(4000);
      }
    },
  },
];

const round = (v, d = 1) => (v === null || v === undefined ? "-" : v.toFixed(d));
const browser = await playwright[o.browser].launch({
  headless: o.headless,
  args: o.browser === "chromium" ? (o.headless ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : ["--ignore-gpu-blocklist"]) : [],
  ...(process.env.BROWSER_PATH ? { executablePath: process.env.BROWSER_PATH } : {}),
});
const open = async () => {
  const context = await browser.newContext({ viewport: { width, height }, ...(o.headless ? {} : { deviceScaleFactor: 2 }) });
  await context.addInitScript((q) => {
    sessionStorage.setItem("f1:perf", "1");
    if (q !== "auto") localStorage.setItem("f1:3d-quality", q);
  }, o.quality);
  return context.newPage();
};
const ready = (page) => page.locator('[data-scene="ready"]').first().waitFor({ timeout: 90_000 });

const results = [];
for (const s of SCENES.filter((x) => !o.only || x.name.toLowerCase().includes(o.only.toLowerCase()))) {
  const page = await open();
  try {
    await page.goto(o.url + s.path, { waitUntil: "load" });
    if (s.opens) await s.opens(page);
    await ready(page);
    if (s.before) await s.before(page);
    await page.waitForTimeout(1500); // shaders compile in the first frames
    // Fold the panel away: it would cover the car and cost time of its own.
    await page.evaluate(() => document.querySelectorAll("[data-perf-panel]").forEach((d) => (d.open = false)));
    await page.evaluate(() => window.__f1perf.reset());
    await s.run(page);
    results.push({ benchmark: s.name, ...(await page.evaluate(() => window.__f1perf.read()))[0] });
    console.log(`measured  ${s.name}`);
  } catch (e) {
    results.push({ benchmark: s.name, error: String(e).split("\n")[0] });
    console.log(`failed    ${s.name}: ${String(e).split("\n")[0]}`);
  }
  await page.context().close();
}

if (!o.only || "moving between pages".includes(o.only.toLowerCase())) {
  // From the click until the new page's heading is up, one visitor, warm.
  const page = await open();
  await page.goto(`${o.url}/calendar`, { waitUntil: "networkidle" });
  const nav = page.getByRole("navigation").first();
  const times = [];
  for (const [link, heading] of [["Standings", "Driver standings"], ["Garage", "Garage"], ["Replay", "Lap replay"], ["Strategy", /strateg/i], ["Predictions", /predict/i], ["Calendar", /calendar/i]]) {
    const from = Date.now();
    await nav.getByRole("link", { name: link, exact: true }).click();
    await page.getByRole("heading", { level: 1, name: heading }).waitFor({ timeout: 30_000 });
    times.push({ to: link, ms: Date.now() - from });
    await page.waitForTimeout(500);
  }
  results.push({ benchmark: "Moving between pages", transitions: times });
  await page.context().close();
}
await browser.close();

const drawn = results.filter((r) => r.scene);
if (drawn[0]) console.log(`\n${drawn[0].gpu}\n${o.browser}, ${o.size}, quality ${o.quality}${o.headless ? ", NO WINDOW: software drawing, so the frame rates say nothing about a graphics card" : ""}\n`);
console.table(Object.fromEntries(drawn.map((r) => [r.benchmark, {
  "fps avg": round(r.frames?.average_fps, 0), "fps 1% low": round(r.frames?.low_1pct_fps, 0), "frame ms p95": round(r.frames?.frame_ms.p95),
  "code ms": round(r.cpu_ms?.median), "gpu ms": round(r.gpu_ms?.median), draws: r.draw_calls, "k triangles": Math.round(r.triangles / 1000),
  "ready ms": round(r.scene_ready_ms, 0), "heap MB": round(r.js_heap_mb, 0), quality: r.quality, pixels: r.drawn_at.join("x"),
}])));
const moves = results.at(-1)?.transitions;
if (moves) console.log("Moving between pages:", moves.map((m) => `${m.to} ${m.ms} ms`).join(", "));
if (o.out) await writeFile(o.out, JSON.stringify({ taken_at: new Date().toISOString(), options: o, results }, null, 2));
if (results.some((r) => r.error)) process.exitCode = 1;
