import { expect, test, type Page } from "@playwright/test";

// Self-contained: the browser's API calls are fulfilled from fixtures, so this needs only the built web app.
const driver = (ref: string, code: string, given: string, family: string, number: number) => ({ id: ref, ref, code, given_name: given, family_name: family, number });
const RUN = {
  id: "00000000-0000-0000-0000-000000000001",
  season: 2025,
  round: 5,
  model_version: "1.2.0",
  created_at: "2025-05-03T16:00:00Z",
  grid_source: "official",
  drivers: [
    { driver: driver("norris", "NOR", "Lando", "Norris", 4), team_ref: "mclaren", grid: 1, win_prob: 0.412, podium_prob: 0.8, points_prob: 0.97, expected_position: 2.1, position_ci95: [1, 5], dnf_prob: 0.04 },
    { driver: driver("max_verstappen", "VER", "Max", "Verstappen", 1), team_ref: "red_bull", grid: 2, win_prob: 0.35, podium_prob: 0.75, points_prob: 0.96, expected_position: 2.4, position_ci95: [1, 6], dnf_prob: 0.05 },
    { driver: driver("sargeant", "SAR", "Logan", "Sargeant", 2), team_ref: "williams", grid: 3, win_prob: 0, podium_prob: 0.01, points_prob: 0.2, expected_position: 2.9, position_ci95: [2, 3], dnf_prob: 0.1 },
  ],
};
const HISTORY = [
  { id: RUN.id, created_at: RUN.created_at, grid_source: "official", model_version: "1.2.0" },
  { id: "00000000-0000-0000-0000-000000000002", created_at: "2025-05-01T10:00:00Z", grid_source: "predicted", model_version: "1.2.0" },
];
const COLORS: Record<string, string> = { mclaren: "#ff8000", red_bull: "#3671c6", williams: "#64c4ff" };

async function mockApi(page: Page, found = true) {
  const notFound = { type: "about:blank", title: "Not Found", status: 404, detail: "No prediction run for this race" };
  await page.route(/\/v1\/predictions\/2025\/5$/, (route) =>
    route.fulfill(found ? { json: RUN } : { status: 404, contentType: "application/problem+json", json: notFound }),
  );
  await page.route(/\/v1\/predictions\/2025\/5\/history$/, (route) => route.fulfill({ json: found ? HISTORY : [] }));
  await page.route(/\/v1\/teams\/[a-z_]+$/, (route) => {
    const ref = new URL(route.request().url()).pathname.split("/").at(-1)!;
    return route.fulfill({ json: { ref, name: ref, color: COLORS[ref] ?? "#888888" } });
  });
}

test("prediction table shows probabilities, range bars and sorts by column", async ({ page }) => {
  await mockApi(page);
  await page.goto("/predictions/2025/5");
  await expect(page.getByText("Official grid")).toBeVisible();
  await expect(page.getByRole("link", { name: "Model v1.2.0" })).toHaveAttribute("href", "/methodology");

  const nor = page.getByRole("row", { name: /NOR/ });
  await expect(nor.getByText("41.2%")).toBeVisible();
  await expect(nor.getByRole("img", { name: "Expected P2.1, 95% range P1 to P3" })).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(4);
  await expect(page.locator("body")).not.toContainText("NaN");

  const dnf = page.getByRole("columnheader", { name: /DNF/ });
  await dnf.getByRole("button").click();
  await expect(dnf).toHaveAttribute("aria-sort", "descending");
  await expect(page.getByRole("row").nth(1)).toContainText("SAR");

  await page.getByText("Earlier runs (1)").click();
  await expect(page.getByText(/predicted grid/)).toBeVisible();
});

test("a race without a run shows the publish note, not an error", async ({ page }) => {
  await mockApi(page, false);
  await page.goto("/predictions/2025/5");
  await expect(page.getByText("Predictions are published after qualifying")).toBeVisible();
  await expect(page.getByText(/couldn't/i)).toHaveCount(0);
});

test("the 3D grid is a choice beside the table and says who is selected", async ({ page }) => {
  await mockApi(page);
  await page.goto("/predictions/2025/5");
  await expect(page.getByRole("row", { name: /NOR/ })).toBeVisible();
  await expect(page.locator("canvas")).toHaveCount(0); // nothing heavy until it is asked for
  await page.getByRole("button", { name: "3D grid" }).click();
  await expect(page.locator('[data-scene="ready"]')).toBeVisible({ timeout: 25_000 });
  await page.getByRole("button", { name: "Predicted finish" }).click();
  await expect(page.getByRole("button", { name: "Predicted finish" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Table", exact: true }).click();
  await expect(page.getByRole("row")).toHaveCount(4);
});
