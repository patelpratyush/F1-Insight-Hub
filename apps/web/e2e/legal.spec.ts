import { expect, test } from "@playwright/test";

for (const [link, heading] of [
  ["Privacy", "Privacy policy"],
  ["Terms", "Terms of use"],
  ["About", "About"],
] as const) {
  test(`footer links to ${link}`, async ({ page }) => {
    await page.goto("/");
    await page.getByRole("contentinfo").getByRole("link", { name: link }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading, exact: true })).toBeVisible();
  });
}
