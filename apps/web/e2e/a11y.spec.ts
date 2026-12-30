import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { submitAuth } from "./auth-helpers";

// Key pages (seeded 2025 data, see browse.spec.ts). The app ships one (dark) theme, so
// each page is audited once.
const PUBLIC_PAGES = [
  "/",
  "/calendar",
  "/races/2025/1",
  "/drivers/norris",
  "/teams/mclaren",
  "/live/990001",
  "/telemetry",
  "/replay",
  "/news",
  "/predictions",
  "/strategy",
  "/methodology",
  "/privacy",
  "/terms",
  "/about",
  "/unsubscribe?token=x",
  "/sign-in",
];

async function seriousViolations(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  return violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.nodes.length} node(s) ${v.nodes[0]?.target.join(" ") ?? ""}`);
}

for (const path of PUBLIC_PAGES) {
  test(`no serious or critical axe violations on ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(await seriousViolations(page)).toEqual([]);
  });
}

test("signed-in pages have no serious or critical axe violations", async ({ page }) => {
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("A11y");
  await page.getByLabel("Email").fill(`e2e-a11y-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("correct-horse-battery");
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);
  for (const path of ["/standings", "/favorites", "/settings/notifications", "/fantasy"]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    expect(await seriousViolations(page), path).toEqual([]);
  }
});

test("command palette works keyboard-only", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("ControlOrMeta+k");
  await page.keyboard.type("norris");
  await expect(page.getByRole("option", { name: /Lando Norris/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/drivers\/norris$/);
});

test("reduced motion disables transitions and animations", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/news");
  const moving = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("body *")].filter((el) => {
      const s = getComputedStyle(el);
      const secs = (v: string) => Math.max(...v.split(",").map((x) => parseFloat(x) || 0));
      return secs(s.animationDuration) > 0.01 || secs(s.transitionDuration) > 0.01;
    }).length,
  );
  expect(moving).toBe(0);
});
