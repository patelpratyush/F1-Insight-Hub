import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const notice = (page: Page) => page.getByText(/Showing saved data from \d+ \w+ \d{4}/).filter({ visible: true });

/** What each page must still show with no API and no database behind the site. */
const PAGES: [path: string, heading: string | RegExp, shows: string | RegExp][] = [
  ["/calendar?season=2026", "2026 calendar", "Abu Dhabi Grand Prix"],
  ["/standings", "Driver standings", "Norris"],
  ["/races/2026/23", "Abu Dhabi Grand Prix", "Yas Marina"],
  ["/drivers/leclerc", /Leclerc/, "Ferrari"],
  ["/teams/ferrari", "Ferrari", "Leclerc"],
  ["/telemetry?season=2026", "Telemetry", "Abu Dhabi Grand Prix"],
  ["/telemetry/2026/23/Q", "Qualifying", "Select two comparable laps"],
  ["/replay?season=2026", "Lap replay", "Abu Dhabi Grand Prix"],
  ["/pit-stops/2026/23", "Pit stops and tyre strategy", "Tyre stints"],
  ["/predictions/2026/23", "Race prediction", "Expected position"],
];

for (const [path, heading, shows] of PAGES) {
  test(`${path} shows saved data and says so`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(path);
    await expect(page.getByRole("heading", { name: heading, level: 1 })).toBeVisible();
    await expect(page.locator("main").getByText(shows).first()).toBeVisible();
    await expect(notice(page)).toHaveCount(1);
    expect(errors).toEqual([]);
  });
}

for (const path of ["/", "/predictions", "/methodology", "/garage", "/strategy"]) {
  test(`${path} opens`, async ({ page }) => {
    const response = await page.goto(path);
    expect(response!.status()).toBe(200);
    // A page put together during an outage has to look for the API again, not stay as it is until the next deployment.
    const kept = /s-maxage=(\d+)/.exec((await response!.headerValue("cache-control")) ?? "")?.[1];
    expect(Number(kept ?? 0)).toBeLessThanOrEqual(60);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText("This page didn't load")).toHaveCount(0);
  });
}

test("the home page still has the season on it", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("main")).toContainText("standings");
  await expect(page.getByText("Race data can't be reached")).toHaveCount(0);
});

test("a ghost comparison replays from saved laps", async ({ page }) => {
  await page.goto("/replay/2026/23?session=Q");
  await expect(page.getByRole("slider", { name: "Replay position" })).toBeVisible({ timeout: 20_000 });
  await expect(notice(page)).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Turn 1", exact: false }).first()).toBeVisible({ timeout: 20_000 });
});

test("laps that aren't saved say so instead of 'not found'", async ({ page }) => {
  await page.goto("/replay/2026/23?session=Q&a=norris:1&b=leclerc:1");
  await expect(page.getByText("there is no saved copy of this")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("link", { name: "Watch the quickest laps" }).click();
  await expect(page.getByRole("slider", { name: "Replay position" })).toBeVisible({ timeout: 20_000 });
});

test("only laps that can be opened are offered", async ({ page }) => {
  await page.goto("/replay/2026/6?session=Q");
  const driver = page.getByRole("combobox", { name: "First car driver" });
  await expect(driver.locator("option")).toHaveText(["Andrea Kimi Antonelli", "Max Verstappen", "Lewis Hamilton"], { timeout: 20_000 });
  for (const [name, ref] of [["Lewis Hamilton", "hamilton:27"], ["Max Verstappen", "max_verstappen:25"]] as const) {
    await driver.selectOption({ label: name });
    await expect(page.getByText("Loading the lap")).toBeVisible();
    await expect(driver).toHaveValue(ref.split(":")[0]!); // straight away, not when it has loaded
    await expect(page).toHaveURL(new RegExp(`a=${ref}&`), { timeout: 20_000 });
    await expect(page.getByText("Loading the lap")).toHaveCount(0, { timeout: 20_000 });
    await expect(page.getByRole("slider", { name: "Replay position" })).toBeVisible();
    await expect(driver).toHaveValue(ref.split(":")[0]!);
  }

  await page.goto("/telemetry/2026/6/Q");
  await expect(page.getByText("traces only for the quickest lap of")).toBeVisible();
  for (const [name, code] of [["Andrea Kimi Antonelli", "ANT Lap 27"], ["Max Verstappen", "VER Lap 25"]] as const) {
    await page.getByRole("combobox", { name: "Driver" }).selectOption({ label: name });
    await page.getByRole("row", { name: code }).click();
  }
  await expect(page.getByText("Track (lap A speed)")).toBeVisible();
  await page.getByRole("combobox", { name: "Driver" }).selectOption({ label: "Fernando Alonso" });
  await expect(page.locator('tr[aria-label^="ALO"]:not([aria-disabled])')).toHaveCount(0);
});

test("strategies are still simulated, in the browser, and said to be", async ({ page }) => {
  await page.goto("/strategy");
  await page.getByRole("combobox", { name: "Circuit" }).selectOption({ label: "2026 Abu Dhabi Grand Prix" });
  await expect(page.getByText(/what a typical stop cost in the 20\d\d race here/)).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Add strategy" }).click();
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText(/your browser ran the 5,000 races itself/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "The race lap by lap" })).toBeVisible();
});

test("what can't be saved says why", async ({ page }) => {
  await page.goto("/news");
  await expect(page.getByText("News can't be reached right now")).toBeVisible();
  await page.goto("/races/1999/1");
  await expect(page.getByText("This page didn't load")).toBeVisible();
});

test("the notice is accessible", async ({ page }) => {
  await page.goto("/standings");
  await expect(notice(page)).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
});

test("search engines and shared links get what they need", async ({ page, request, baseURL }) => {
  const robots = await (await request.get("/robots.txt")).text();
  expect(robots).toContain("Disallow: /*?");
  expect(robots).toMatch(/Sitemap: http\S+\/sitemap\.xml/);
  const sitemap = await (await request.get("/sitemap.xml")).text();
  // Which races there are depends on the data the site was built with.
  for (const path of ["/standings", "/races/\\d{4}/\\d+", "/predictions/\\d{4}/\\d+"]) expect(sitemap).toMatch(new RegExp(`${path}</loc>`));
  expect(sitemap).not.toMatch(/<loc>[^<]*\?/);

  await page.goto("/standings");
  await expect(page).toHaveTitle("Standings · F1 Insight Hub");
  const image = new URL((await page.locator('meta[property="og:image"]').getAttribute("content"))!);
  const picture = await request.get(new URL(image.pathname, baseURL).href);
  expect(picture.headers()["content-type"]).toBe("image/png");
});

test("an address that leads nowhere says so, and leads on", async ({ page }) => {
  const response = await page.goto("/no/such/page");
  expect(response!.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
  await page.getByRole("link", { name: "See the calendar" }).click();
  await expect(page).toHaveURL(/\/calendar$/);
});

test("the home page loads nothing ahead until a link is pointed at", async ({ page }) => {
  const ahead: string[] = [];
  page.on("request", (r) => { if (r.url().includes("_rsc=")) ahead.push(new URL(r.url()).pathname); });
  await page.goto("/");
  await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 300) { scrollTo(0, y); await new Promise((next) => setTimeout(next, 60)); } });
  await page.waitForTimeout(500);
  expect(ahead).toEqual([]);
  await page.getByRole("link", { name: "About" }).hover();
  await expect.poll(() => new Set(ahead)).toEqual(new Set(["/about"]));
});
