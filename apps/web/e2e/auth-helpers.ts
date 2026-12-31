import type { Page } from "@playwright/test";

/**
 * Press the sign-in or sign-up button as a visitor of our own. Better Auth allows 3 tries per 10 s from one
 * address; parallel specs share the machine's, and waiting for each other used up their time limits.
 * The limit itself stays on. (Hosts such as Vercel set this header themselves, so it can't be spoofed there.)
 */
export async function submitAuth(page: Page, button: "Sign up" | "Sign in"): Promise<void> {
  const part = () => Math.floor(Math.random() * 254) + 1;
  const visitor = `10.${part()}.${part()}.${part()}`;
  await page.route(/\/api\/auth\/sign-(up|in)\//, (r) => r.continue({ headers: { ...r.request().headers(), "x-forwarded-for": visitor } }));
  const [response] = await Promise.all([
    page.waitForResponse((r) => /\/api\/auth\/sign-(up|in)\//.test(r.url())),
    page.getByRole("button", { name: button }).click(),
  ]);
  if (response.status() === 429) throw new Error("The sign-in rate limit is shared between tests again");
}
