import { expect, test, type Page } from "@playwright/test";

// Self-contained: the browser's two API calls are fulfilled from small fixtures, so this needs
// only the built web app. Lap a runs 0..10 s, lap b 0..11 s, on an 11-point shared grid.
const N = 11;
const grid = Array.from({ length: N }, (_, i) => i);
const channels = (time: number[]) => ({
  time_s: time,
  speed_kph: grid.map(() => 200),
  throttle_pct: grid.map(() => 100),
  brake: grid.map(() => false),
  gear: grid.map(() => 7),
  rpm: grid.map(() => 11000),
});
const timeA = grid.map((i) => i);
const timeB = grid.map((i) => i * 1.1);
const COMPARE = {
  distance_m: grid.map((i) => i * 500),
  a: channels(timeA),
  b: channels(timeB),
  delta_s: grid.map((i) => Math.round((timeB[i]! - timeA[i]!) * 1000) / 1000),
  truncated: false,
  quality: "good",
};
const TRACK = {
  x: grid.map((i) => Math.cos((2 * Math.PI * i) / (N - 1)) * 1000),
  y: grid.map((i) => Math.sin((2 * Math.PI * i) / (N - 1)) * 500),
};
const URL = "/replay/2024/5?session=R&a=max_verstappen:12&b=leclerc:12";

async function mockApi(page: Page, status = 200) {
  const problem = { type: "about:blank", title: "Telemetry unavailable", status, detail: "Telemetry is not enabled yet" };
  await page.route(/\/v1\/telemetry\/2024\/5\/R\/compare\?/, (route) =>
    route.fulfill({ status, contentType: status === 200 ? "application/json" : "application/problem+json", json: status === 200 ? COMPARE : problem }),
  );
  await page.route(/\/v1\/telemetry\/2024\/5\/R\/track\?/, (route) =>
    route.fulfill({ status, contentType: status === 200 ? "application/json" : "application/problem+json", json: status === 200 ? TRACK : problem }),
  );
}

test.describe("lap replay with reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("starts paused; Space toggles play; ArrowRight seeks 1 s and the gap follows", async ({ page }) => {
    await mockApi(page);
    await page.goto(URL);
    const time = page.getByTestId("replay-time");
    const gap = page.getByTestId("replay-gap");
    await expect(page.getByRole("img", { name: "Track map" })).toBeVisible();
    await expect(page.getByTestId("track-car")).toHaveCount(2);
    await expect(page.getByRole("button", { name: "Play" })).toBeVisible();
    await expect(time).toHaveText("0.000");
    await expect(gap).toHaveText("Level");
    await page.waitForTimeout(300);
    await expect(time).toHaveText("0.000"); // still paused

    const player = page.getByRole("group", { name: "Lap replay" });
    await player.focus();
    await page.keyboard.press("ArrowRight");
    await expect(time).toHaveText("1.000");
    await expect(gap).toHaveText("VER ahead by 0.100 s");

    await page.keyboard.press(" ");
    await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
    await expect.poll(async () => Number(await time.textContent())).toBeGreaterThan(1.2);
    await page.keyboard.press(" ");
    await expect(page.getByRole("button", { name: "Play" })).toBeVisible();
  });

  test("says so when telemetry is not enabled", async ({ page }) => {
    await mockApi(page, 503);
    await page.goto(URL);
    await expect(page.getByText("Telemetry isn't enabled yet")).toBeVisible();
  });
});

test("plays on its own without reduced motion", async ({ page }) => {
  await mockApi(page);
  await page.goto(URL);
  await expect(page.getByRole("button", { name: "Pause" })).toBeVisible();
});
