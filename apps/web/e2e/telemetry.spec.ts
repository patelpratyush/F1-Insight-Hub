import { expect, test } from "@playwright/test";

// Seeded by apps/worker/scripts/seed_telemetry.py (after seed_browse.py): 2025 round 1 race,
// NOR lap 12 (90.0 s) and VER lap 12 (90.2 s) with telemetry, NOR lap 13 an out lap.
// Needs the api running with S3_* settings, like CI.

test("compare two laps: synced charts, delta sign and LCP budget", async ({ page }) => {
  await page.goto("/telemetry?season=2025");
  await expect(page.getByText("Telemetry is available from 2023 onwards")).toBeVisible();
  await page.getByRole("link", { name: "Race · Ready" }).click();
  await expect(page).toHaveURL(/\/telemetry\/2025\/1\/R$/);

  await page.getByLabel("Driver").selectOption("norris");
  await expect(page.getByRole("row", { name: "NOR Lap 13" })).toHaveAttribute("aria-disabled", "true");
  await page.getByRole("row", { name: "NOR Lap 12" }).click();
  await expect(page).toHaveURL(/\?a=norris:12$/);
  await page.getByLabel("Driver").selectOption("max_verstappen");
  await page.getByRole("row", { name: "VER Lap 12" }).click();
  await expect(page).toHaveURL(/\?a=norris:12&b=max_verstappen:12$/);

  await expect.poll(() => page.locator("figure canvas").count()).toBeGreaterThanOrEqual(4);
  // delta = time_b - time_a > 0: NOR (lap A) was faster.
  await expect(page.getByTestId("delta-summary")).toHaveText(/^NOR L12 ahead by 0\.\d{3} s$/);

  const speed = page.getByRole("figure", { name: "Speed (km/h)" });
  const plot = speed.locator(".u-over");
  const box = await plot.boundingBox();
  if (!box) throw new Error("speed chart has no plot area");
  await plot.hover({ position: { x: box.width * 0.4, y: box.height / 2 } });
  await expect(speed).not.toHaveAttribute("data-cursor-index", "");
  const idx = await speed.getAttribute("data-cursor-index");
  for (const name of ["Throttle (%)", "Brake", "Gear", "Delta (s)"]) {
    await expect(page.getByRole("figure", { name })).toHaveAttribute("data-cursor-index", idx!);
  }

  // Fresh load of the shareable compare URL: largest contentful paint within budget.
  await page.goto("/telemetry/2025/1/R?a=norris:12&b=max_verstappen:12");
  const lcp = await page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        new PerformanceObserver((list) => resolve(list.getEntries().at(-1)!.startTime)).observe({
          type: "largest-contentful-paint",
          buffered: true,
        });
      }),
  );
  expect(lcp).toBeLessThan(2000);
});
