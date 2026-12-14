import { expect, test } from "@playwright/test";
import { submitAuth } from "./auth-helpers";

test("favorite a driver and persist notification settings", async ({ page, context, baseURL }) => {
  await context.grantPermissions(["notifications"], { origin: baseURL ?? "http://localhost:3000" });
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill("E2E Notify");
  await page.getByLabel("Email").fill(`e2e-notify-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("correct-horse-battery");
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);

  await page.goto("/drivers/norris");
  const fav = page.getByRole("button", { name: "Favorite Lando Norris" });
  await expect(fav).toHaveAttribute("aria-pressed", "false");
  await fav.click();
  await expect(fav).toHaveAttribute("aria-pressed", "true");
  await expect(fav).toBeEnabled();

  await page.goto("/favorites");
  await expect(page.getByRole("link", { name: /norris/ })).toHaveAttribute("href", "/drivers/norris");

  await page.goto("/settings/notifications");
  const email = page.getByLabel("Email notifications");
  if (await page.getByText("Email notifications aren't available yet.").isVisible()) {
    await expect(email).toBeDisabled();
  } else {
    await email.check();
  }
  await page.getByLabel("Quiet hours start").fill("22:00");
  await page.getByLabel("Quiet hours end").fill("07:00");
  await page.getByLabel("Race results").check();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Saved")).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Quiet hours start")).toHaveValue("22:00");
  await expect(page.getByLabel("Quiet hours end")).toHaveValue("07:00");
  await expect(page.getByLabel("Race results")).toBeChecked();

  // Push needs VAPID keys on the api; skip that step when it is not configured.
  if (await page.getByText("Push notifications aren't available yet.").isVisible()) return;
  await page.getByRole("button", { name: "Enable push on this device" }).click();
  await expect(page.getByRole("status")).toContainText(/Push is enabled|doesn't support|blocked|Couldn't/);
});

test("anonymous favorite button sends to sign-in with next", async ({ page }) => {
  await page.goto("/drivers/norris");
  await page.getByRole("main").getByRole("link", { name: /Favorite/ }).click();
  await expect(page).toHaveURL(/\/sign-in\?next=%2Fdrivers%2Fnorris/);
});

test("unsubscribe page never acts on GET", async ({ page }) => {
  await page.goto("/unsubscribe?token=bogus");
  await expect(page.getByRole("button", { name: "Unsubscribe" })).toBeVisible();
  await page.getByRole("button", { name: "Unsubscribe" }).click();
  await expect(page.getByText("If the link was valid, you are unsubscribed.")).toBeVisible();
});
