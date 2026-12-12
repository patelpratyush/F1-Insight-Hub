import { expect, test, type Page } from "@playwright/test";

import { submitAuth } from "./auth-helpers";

// Needs `apps/worker/scripts/seed_fantasy.py --season 2024` (an open round with e2e_* drivers
// and prices). An earlier season than the browse fixtures (2025) keeps those pages unaffected.
const SEASON = 2024;
const PICKS = ["Di Draft", "Ed Esses", "Fi Flag", "Gus Grid", "Hal Hairpin", "Verde", "Aurum"];

async function signUp(page: Page, name: string) {
  await page.goto("/sign-up");
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email").fill(`e2e-fantasy-${name.split(" ")[0]}-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("correct-horse-battery");
  await submitAuth(page, "Sign up");
  await expect(page).toHaveURL(/\/standings/);
}

async function buildTeam(page: Page, teamName: string) {
  await page.goto(`/fantasy/team?season=${SEASON}`);
  for (const pick of PICKS) await page.getByRole("button", { name: new RegExp(`^${pick},`) }).click();
  await page.getByRole("radio", { name: "Captain Di Draft" }).check();
  await page.getByLabel("Team name").fill(teamName);
  await page.getByRole("button", { name: "Save team" }).click();
  await expect(page.getByText("Team saved", { exact: true })).toBeVisible();
  await page.reload(); // persisted server-side, not just optimistic
  await expect(page.getByLabel("Team name")).toHaveValue(teamName);
}

test("two users build teams and meet on a league leaderboard", async ({ page, browser, baseURL }) => {
  const suffix = Date.now().toString().slice(-5);
  const alphaTeam = `Alpha ${suffix}`;
  const bravoTeam = `Bravo ${suffix}`;

  await signUp(page, "Alice Fantasy");
  await buildTeam(page, alphaTeam);

  await page.goto(`/fantasy/leagues?season=${SEASON}`);
  await page.getByRole("button", { name: "Create league" }).click();
  await page.getByLabel("League name").fill(`League ${suffix}`);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page).toHaveURL(/\/fantasy\/leagues\/[0-9a-f-]{36}$/);
  const code = (await page.locator("code").innerText()).trim();
  expect(code).toMatch(/^[A-Z2-9]{8}$/);
  const leagueUrl = page.url();

  const bob = await browser.newContext({ baseURL: baseURL ?? "http://localhost:3000" });
  const bobPage = await bob.newPage();
  await signUp(bobPage, "Bob Fantasy");
  // Messy input is normalised before it is sent.
  await bobPage.goto(`/fantasy/leagues?season=${SEASON}`);
  await bobPage.getByLabel("Invite code").fill(` ${code.slice(0, 4).toLowerCase()}-${code.slice(4)} `);
  await bobPage.getByRole("button", { name: "Join league" }).click();
  await expect(bobPage).toHaveURL(leagueUrl);
  await expect(bobPage.locator("code")).toHaveCount(0); // members never see the code
  await buildTeam(bobPage, bravoTeam);

  for (const p of [page, bobPage]) {
    await p.goto(leagueUrl);
    const board = p.getByRole("table", { name: "Leaderboard" });
    await expect(board.getByRole("row", { name: new RegExp(alphaTeam) })).toBeVisible();
    await expect(board.getByRole("row", { name: new RegExp(bravoTeam) })).toBeVisible();
    await expect(board.getByRole("row", { name: /\(you\)/ })).toHaveCount(1);
  }
  await bob.close();
});

test("a wrong invite code gets the generic error", async ({ page }) => {
  await signUp(page, "Carol Fantasy");
  await page.goto(`/fantasy/leagues?season=${SEASON}`);
  await expect(page.getByText("You are not in any leagues yet")).toBeVisible();
  await page.getByLabel("Invite code").fill("ZZZZZZZZ");
  await page.getByRole("button", { name: "Join league" }).click();
  await expect(page.getByText("Invite not found", { exact: true })).toBeVisible();
});
