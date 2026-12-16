import { expect, test } from "@playwright/test";
import { submitAuth } from "./auth-helpers";

test("standings are public: a signed-out visitor sees them", async ({ page }) => {
  await page.goto("/standings");
  await expect(page).toHaveURL(/\/standings$/);
  await expect(page.getByRole("heading", { name: "Driver Standings" })).toBeVisible();
});

test("sign up, return to standings, and see ingested data", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("E2E User");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill("correct-horse-battery");
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);
  await expect(page.getByRole("heading", { name: "Driver Standings" })).toBeVisible();
  await expect(page.getByRole("row").first()).toBeVisible();
  await expect(page.getByText(/Updated|stale|No data yet/)).toBeVisible();
});

test("signing in with next=/standings returns there", async ({ page }) => {
  const email = `e2e-return-${Date.now()}@example.com`;
  const password = "correct-horse-battery";
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("E2E Return");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);
  await page.context().clearCookies();

  await page.goto("/sign-in?next=%2Fstandings");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign in");
  await expect(page).toHaveURL(/\/standings$/);
  await expect(page.getByRole("heading", { name: "Driver Standings" })).toBeVisible();
});

test("open redirect via next param is ignored", async ({ page, baseURL }) => {
  const email = `e2e-redirect-${Date.now()}@example.com`;
  const password = "correct-horse-battery";
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("E2E Redirect");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);
  await page.context().clearCookies();

  await page.goto("/sign-in?next=https://evil.com");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign in");
  await expect(page).toHaveURL(new URL("/standings", baseURL).toString());
});
