import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const SITES = { "hosts are gone": "http://localhost:3100", "nothing is configured": "http://localhost:3101" };

for (const [when, site] of Object.entries(SITES)) {
  test.describe(when, () => {
    test.use({ baseURL: site });

    for (const [path, title] of [["/sign-in", "Sign in"], ["/sign-up", "Create account"]] as const) {
      test(`${path} explains instead of offering a form`, async ({ page }) => {
        await page.goto(path);
        await expect(page.getByText("Accounts are unavailable right now")).toBeVisible();
        await expect(page.getByRole("heading", { level: 1, name: title })).toHaveCount(1);
        await expect(page.locator("main input")).toHaveCount(0);
        expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
        await page.getByRole("link", { name: "3D garage" }).click();
        await expect(page.getByRole("heading", { level: 1, name: "Garage" })).toBeVisible();
      });
    }

    test("pages that need an account lead there, also with an old sign-in cookie", async ({ page, context }) => {
      const paths = ["/favorites", "/fantasy", "/fantasy/team", "/fantasy/leagues", "/settings/account", "/settings/notifications"];
      for (const path of paths.slice(0, 2)) {
        await page.goto(path);
        await expect(page.getByText("Accounts are unavailable right now")).toBeVisible();
      }
      await context.addCookies([{ name: "better-auth.session_token", value: "old.session", url: site }]);
      for (const path of paths) {
        await page.goto(path);
        await expect(page.getByText("Accounts are unavailable right now")).toBeVisible();
      }
    });

    test("an unsubscribe that didn't get through says so", async ({ page }) => {
      await page.goto("/unsubscribe?token=abc");
      await page.getByRole("button", { name: "Unsubscribe" }).click();
      await expect(page.getByText("That didn't go through")).toBeVisible();
    });

    test("public pages don't need any of it", async ({ page }) => {
      for (const path of ["/", "/drivers/leclerc", "/races/2026/23", "/replay/2026/23?session=Q", "/predictions/2026/23", "/strategy"]) {
        expect((await page.goto(path))!.status()).toBe(200);
        await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
        await expect(page.getByText("This page didn't load")).toHaveCount(0);
      }
    });
  });
}

for (const [when, site] of Object.entries(SITES)) {
  test(`${when}: the sign-in service answers with a reason`, async ({ request }) => {
    const response = await request.post(`${site}/api/auth/sign-in/email`, { data: { email: "a@b.test", password: "not-a-password" }, headers: { origin: site } });
    expect(response.status()).toBe(503);
    expect(((await response.json()) as { message: string }).message).toContain("can't be reached");
  });
}
