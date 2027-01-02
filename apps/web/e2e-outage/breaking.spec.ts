import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

// The API is there, but not well. One fake API serves these tests, so they run one after the other.
test.describe.configure({ mode: "serial" });
test.use({ baseURL: "http://localhost:3102" });

const API = "http://localhost:9100";
const mode = (request: APIRequestContext, name: string) => request.post(`${API}/mode/${name}`);
const asked = async (request: APIRequestContext) => Number(await (await request.get(`${API}/asked`)).text());
const notice = (page: Page) => page.getByText(/Showing saved data from \d+ \w+ \d{4}, \d\d:\d\d UTC/).filter({ visible: true });

test("a page made while the API hides behind a browser check shows saved data, then live data by itself", async ({ page, request }) => {
  test.setTimeout(120_000);
  await mode(request, "challenge");
  await page.goto("/standings?season=2026");
  await expect(page.locator("main").getByText("Norris").first()).toBeVisible();
  await expect(notice(page)).toHaveCount(1);
  for (const path of ["/calendar?season=2026", "/drivers/leclerc", "/teams/ferrari", "/races/2026/23"]) {
    await page.goto(path);
    await expect(notice(page)).toHaveCount(1);
  }
  // Five pages and a dozen kinds of data: the API was left alone after the first refusals.
  expect(await asked(request)).toBeLessThanOrEqual(8);

  await page.evaluate(() => Object.assign(window, { sameVisit: true }));
  await mode(request, "ok");
  await expect(notice(page)).toHaveCount(0, { timeout: 90_000 });
  await expect(page.locator("main").getByText("Yas Marina").first()).toBeVisible();
  expect(await page.evaluate(() => "sameVisit" in window)).toBe(true); // nobody had to reload
});

/** What the page itself left uncaught, asked inside the page, so every engine is judged alike. */
const watch = (page: Page) => page.addInitScript(() => {
  const uncaught: string[] = [];
  Object.assign(window, { uncaught });
  addEventListener("error", (e) => { if (e.message) uncaught.push(e.message); });
  addEventListener("unhandledrejection", (e) => uncaught.push(String(e.reason)));
});
const uncaught = (page: Page) => page.evaluate(() => (window as unknown as { uncaught: string[] }).uncaught);

/**
 * WebKit writes a line to the console for an answer it may not read, although the page caught that. Playwright calls
 * every such line a page error, cut at its first colon ("Fetch API cannot load http://localhost:9100/…").
 */
const BLOCKED = /^\/localhost:9100\/v1\/predictions\/2026\/23(\/history)? due to access control checks\.$/;

for (const name of ["challenge", "html", "busy", "broken", "database", "cut", "silent"]) {
  test(`data the browser loads survives an API that is: ${name}`, async ({ page, request, browserName }) => {
    await mode(request, name);
    await watch(page);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    // A page without 3D: other tests measure memory and timing at the same moment.
    await page.goto("/predictions/2026/23");
    await expect(page.getByText("Expected position").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("[data-saved-notice=part]")).toHaveCount(1); // the browser's own, shown unless the page has one
    await expect(notice(page)).toHaveCount(1);
    expect(await uncaught(page)).toEqual([]);
    // Only a browser check has no header that lets us read it, so only there may WebKit say so, once for each request.
    if (browserName === "webkit" && name === "challenge") {
      expect(errors).toEqual([expect.stringMatching(BLOCKED), expect.stringMatching(BLOCKED)]);
    } else expect(errors).toEqual([]);
    expect(await asked(request)).toBeLessThanOrEqual(30);
    await mode(request, "ok");
  });
}

test("answers are kept: the next visitors don't ask the API again", async ({ page, request }) => {
  await mode(request, "ok");
  const pages = ["/standings?season=2026", "/calendar?season=2026", "/drivers/leclerc", "/teams/ferrari", "/races/2026/23"];
  for (const path of pages) await page.goto(path);
  await mode(request, "ok"); // starts counting again
  for (const path of pages) {
    const html = await (await request.get(path)).text();
    expect(html).not.toContain("Showing saved data from");
  }
  expect(await asked(request)).toBe(0);
});
