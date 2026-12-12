import { expect, test } from "@playwright/test";

// Needs news articles in the database (run the news job against the fixture feeds, or seed them)
// with at least one driver tag.

test("news list renders seeded articles", async ({ page }) => {
  await page.goto("/news");
  await expect(page.getByRole("heading", { name: "News", exact: true })).toBeVisible();
  await expect(page.getByRole("article").first()).toBeVisible();
  // Titles link out safely.
  const out = page.getByRole("article").first().getByRole("heading").getByRole("link");
  if (await out.count()) await expect(out).toHaveAttribute("rel", "noopener noreferrer");
});

test("filter news by a driver from a tag chip", async ({ page }) => {
  await page.goto("/news");
  const chip = page.locator('ul[aria-label="Tags"] a[href^="/drivers/"]').first();
  const href = await chip.getAttribute("href");
  const ref = decodeURIComponent(href!.replace("/drivers/", ""));
  await page.goto(`/news?driver=${encodeURIComponent(ref)}`);
  await expect(page.getByText(`Showing ${ref}`)).toBeVisible();
  const articles = page.getByRole("article");
  await expect(articles.first()).toBeVisible();
  for (const article of await articles.all()) {
    await expect(article.locator(`a[href="/drivers/${encodeURIComponent(ref)}"]`)).toBeVisible();
  }
  await page.getByRole("link", { name: "All news" }).click();
  await expect(page).toHaveURL(/\/news$/);
});
