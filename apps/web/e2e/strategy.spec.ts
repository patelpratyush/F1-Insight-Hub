import { expect, test } from "@playwright/test";

// Self-contained: the simulate call is fulfilled from a fixture, so this needs only the built web app.
const RESULT = {
  id: "00000000-0000-0000-0000-000000000001",
  params_hash: "abc",
  cached: false,
  comparisons: [
    { index: 1, name: "Two-stop", mean_time_s: 5400.5, p10_s: 5395.2, p90_s: 5406.1, win_prob_vs_best: 0.62, delta_to_best_s: 0 },
    { index: 0, name: "One-stop", mean_time_s: 5402.1, p10_s: 5397.0, p90_s: 5408.3, win_prob_vs_best: 0.38, delta_to_best_s: 1.6 },
  ],
  explanation: {
    headline: "Strategy 2 is 1.6 s quicker on average",
    reasons: ["Strategy 2 runs fresher tyres in the final stint"],
    risks: ["Strategy 2 needs a clean second stop"],
    recommendation: "Run Strategy 2 unless a safety car comes early",
  },
  explanation_source: "fallback",
};
const SIMULATE = /\/v1\/strategy\/simulate$/;

test("build a one-stop and a two-stop, run, and see results within 3 s", async ({ page }) => {
  const bodies: unknown[] = [];
  await page.route(SIMULATE, (route) => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({ status: 200, contentType: "application/json", json: RESULT });
  });
  await page.goto("/strategy");

  await expect(page.getByLabel("Strategy 1 name")).toHaveValue("One-stop");
  await page.getByRole("button", { name: "Add strategy" }).click();
  await page.getByLabel("Strategy 2 name").fill("Two-stop");
  await page.getByRole("button", { name: "Add stint" }).nth(1).click();
  const stop = page.getByRole("slider", { name: "Strategy 2 pit stop 1" });
  const before = Number(await stop.getAttribute("aria-valuenow"));
  await stop.focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft");
  await expect(stop).toHaveAttribute("aria-valuenow", String(before - 2));
  await expect(page.locator("p[role=alert]")).toHaveCount(0); // no field errors (Next's route announcer is also an alert)

  const started = Date.now();
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText("Fastest in 62% of simulations")).toBeVisible({ timeout: 3000 });
  expect(Date.now() - started).toBeLessThan(3000);
  await expect(page.getByText("Auto-generated summary")).toBeVisible();
  await expect(page.getByRole("listitem", { name: "Two-stop (Strategy 2)" })).toBeVisible();

  expect(bodies).toHaveLength(1);
  const body = bodies[0] as { total_laps: number; strategies: { name: string; stints: { laps: number }[] }[] };
  expect(body.strategies.map((s) => [s.name, s.stints.length])).toEqual([
    ["One-stop", 2],
    ["Two-stop", 3],
  ]);
  for (const s of body.strategies) expect(s.stints.reduce((t, x) => t + x.laps, 0)).toBe(body.total_laps);
});

test("a single-compound dry strategy shows a field error without calling the api", async ({ page }) => {
  let calls = 0;
  await page.route(SIMULATE, (route) => {
    calls += 1;
    return route.fulfill({ status: 200, contentType: "application/json", json: RESULT });
  });
  await page.goto("/strategy");
  await page.getByLabel("Stint 2 compound").selectOption("MEDIUM");
  const card = page.getByRole("listitem").filter({ has: page.getByLabel("Strategy 1 name") });
  await expect(card.getByRole("alert")).toHaveText("A dry race must use at least two different dry compounds.");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await page.waitForTimeout(300);
  expect(calls).toBe(0);
  await expect(page.getByText("Simulating…")).toHaveCount(0);
});
