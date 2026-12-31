import { expect, test, type Page } from "@playwright/test";

// Doing the same thing again and again must not leave anything behind. Runs on saved data, so it needs no API.
test.setTimeout(120_000);
test.skip(({ browserName }) => browserName !== "chromium", "Only Chromium lets a test clean up and count memory");
test.use({ reducedMotion: "reduce", viewport: { width: 800, height: 600 } });

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    sessionStorage.setItem("f1:perf", "1");
    localStorage.setItem("f1:3d-quality", "low");
    const live = new Set<WeakRef<WebGLRenderingContext>>();
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, ...args: Parameters<typeof real>) {
      const context = real.apply(this, args);
      if (String(args[0]).startsWith("webgl") && context) live.add(new WeakRef(context as WebGLRenderingContext));
      return context;
    } as typeof real;
    Object.assign(window, { contextsInUse: () => new Set([...live].map((r) => r.deref()).filter((c) => c && !c.isContextLost())).size });
  });
});

const ready = (page: Page) => expect(page.locator('[data-scene="ready"]').first()).toBeVisible({ timeout: 45_000 });
const held = async (page: Page) => {
  await page.waitForTimeout(400);
  const [r] = await page.evaluate(() => window.__f1perf!.read());
  return { geometries: r!.geometries, textures: r!.textures };
};
const contexts = (page: Page) => page.evaluate(() => (window as unknown as { contextsInUse: () => number }).contextsInUse());
/** JavaScript memory in MB after a full clean-up. */
async function heap(page: Page) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("HeapProfiler.collectGarbage");
  const { usedSize } = await cdp.send("Runtime.getHeapUsage");
  await cdp.detach();
  return usedSize / 1e6;
}
/** Waits until what the page holds stays the same for several frames, so a view that was just opened has been drawn and counted. */
const steady = (page: Page) => page.evaluate(async () => {
  const frames = async (n: number) => { for (let i = 0; i < n; i++) await new Promise((next) => requestAnimationFrame(next)); };
  const now = () => window.__f1perf!.read().map((r) => `${r.geometries} ${r.textures} ${JSON.stringify(r.cars)}`).join();
  for (let last = "", same = 0; same < 2;) {
    await frames(2);
    const next = now();
    same = next === last ? same + 1 : 0;
    last = next;
  }
});
/** Two rounds so that everything shared is loaded (the car has several levels of detail), then the same again and again. */
async function settles(page: Page, round: () => Promise<void>, times = 6) {
  await round();
  await round();
  const before = await held(page);
  for (let i = 0; i < times; i++) await round();
  const after = await held(page);
  expect(after.geometries).toBeLessThanOrEqual(before.geometries);
  expect(after.textures).toBeLessThanOrEqual(before.textures);
}

test("changing drivers, views and modes in the garage leaves nothing behind", async ({ page }) => {
  // Tall enough for the car and every button at once: a scene scrolled out of sight isn't drawn, so nothing would be tested.
  await page.setViewportSize({ width: 480, height: 2000 });
  await page.goto("/garage");
  await ready(page);
  const picture = page.locator('[data-scene="ready"]').first();
  const detail = () => page.evaluate(() => Object.keys(window.__f1perf!.read()[0]!.cars.detail).join());
  await settles(page, async () => {
    for (const [name, model] of [["Exploded", "high"], ["Airflow", "low"], ["Power unit", "high"], ["Wireframe", "low"], ["Whole car", "low"]] as const) {
      await page.getByRole("button", { name, exact: true }).last().click();
      await expect.poll(detail, { timeout: 45_000 }).toBe(model); // the full model downloads the first time
      await steady(page);
      await expect(picture).toBeInViewport({ ratio: 1 });
    }
    const drivers = page.getByRole("combobox", { name: /driver/i }).first();
    for (const index of [3, 7, 0]) {
      await drivers.selectOption({ index });
      await steady(page);
    }
    for (const name of ["Front", "Top", "Driver"]) {
      await page.getByRole("button", { name, exact: true }).first().click();
      await steady(page);
    }
  });
});

test("cameras, split screen and seeking in the replay leave nothing behind", async ({ page }) => {
  await page.goto("/replay/2026/23?session=Q");
  await ready(page);
  await settles(page, async () => {
    const cameras = page.getByRole("group", { name: "Camera" }).getByRole("button");
    for (let i = 0; i < (await cameras.count()); i++) await cameras.nth(i).click();
    await page.getByLabel("Split screen").check();
    await page.getByRole("slider", { name: "Replay position" }).fill("30000");
    await page.waitForTimeout(200);
    await page.getByLabel("Split screen").uncheck();
    await page.getByRole("button", { name: "2D map" }).click();
    await page.getByRole("button", { name: /3D/ }).first().click();
    await ready(page);
  }, 2);
  expect(await contexts(page)).toBe(1);
});

test("going between circuits and in and out of the garage gives the graphics back", async ({ page }) => {
  await page.goto("/garage");
  await ready(page);
  const go = (path: string) => page.evaluate((p) => (window as unknown as { next: { router: { push: (p: string) => void } } }).next.router.push(p), path);
  const tour = async () => {
    for (const path of ["/replay/2026/23?session=Q", "/replay/2026/6?session=Q", "/garage"]) {
      await go(path);
      await expect(page).toHaveURL(new RegExp(path.split("?")[0]!));
      await expect(page.locator('[data-scene="ready"]')).toHaveCount(1, { timeout: 45_000 });
      await page.waitForTimeout(700); // the old page's canvas is released just after it goes
      expect(await contexts(page)).toBe(1);
    }
  };
  await tour();
  const [memory, before] = [await heap(page), await held(page)];
  await tour();
  await tour();
  expect((await held(page)).geometries).toBe(before.geometries);
  expect((await heap(page)) - memory).toBeLessThan(8);
});
