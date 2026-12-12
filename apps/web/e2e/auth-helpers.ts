import type { Page } from "@playwright/test";

/** Click the sign-in/up button; when Better Auth's per-IP limit (3 per 10 s) answers 429
 * because parallel specs sign up at once, wait out the window and submit again. */
export async function submitAuth(page: Page, button: "Sign up" | "Sign in"): Promise<void> {
  for (let attempt = 0; attempt < 4; attempt++) {
    const [res] = await Promise.all([
      page.waitForResponse((r) => /\/api\/auth\/sign-(up|in)\//.test(r.url())),
      page.getByRole("button", { name: button }).click(),
    ]);
    if (res.status() !== 429) return;
    const wait = Number(res.headers()["x-retry-after"] ?? "10");
    await page.waitForTimeout((Number.isFinite(wait) ? wait : 10) * 1000 + 500);
  }
}
