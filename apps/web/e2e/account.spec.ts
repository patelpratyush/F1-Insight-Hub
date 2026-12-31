import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { submitAuth } from "./auth-helpers";

test("export my data, delete my account, and the password no longer signs in", async ({ page }) => {
  const email = `e2e-account-${Date.now()}@example.com`;
  const password = "correct-horse-battery";
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("E2E Account");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);

  await page.goto("/settings/account");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Download my data" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("f1-insight-hub-export.json");
  const data = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(data.profile.email).toBe(email);
  expect(data.favorites).toEqual([]);

  await page.getByLabel("Confirm with your password").fill("wrong-password-123");
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Incorrect password." })).toBeVisible();

  await page.getByLabel("Confirm with your password").fill(password);
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page).toHaveURL(/\/\?account=deleted$/);
  await expect(page.getByText("Your account has been deleted.")).toBeVisible();

  await page.goto("/settings/account");
  await expect(page).toHaveURL(/\/sign-in/);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await submitAuth(page, "Sign in");
  // Next.js also renders an empty route-announcer alert; match the sign-in error.
  await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toBeVisible();
  await expect(page).toHaveURL(/\/sign-in/);
});

test("a sign-in form can't be sent before the page is ready, which would put the password in the address", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  // The sign-in form isn't in the server's HTML at all; the sign-up form is there and can't be used yet.
  await page.goto("/sign-in");
  await expect(page.locator("main button:enabled")).toHaveCount(0);
  await page.goto("/sign-up");
  await expect(page.getByRole("button", { name: "Sign up" })).toBeDisabled();
  await expect(page.locator("main form")).toHaveAttribute("method", "post");
  await context.close();
});
