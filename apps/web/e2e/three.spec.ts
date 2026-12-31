import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { oval, ovalAt, OVAL_M, steadyLap } from "../src/three/replay/fixtures";

// The 3D views, on whatever WebGL the machine has (software on CI). Self-contained: API calls come from fixtures.
const lap = (seconds: number) => steadyLap(seconds);
const [A, B] = [lap(80), lap(82)];
const N = A.channels.time_s.length;
const along = Array.from({ length: N }, (_, i) => (i / (N - 1)) * OVAL_M);
const side = { entry_kph: 73, min_kph: 73, min_at_m: 557, exit_kph: 73, gear_at_min: 4, brake_start_m: 450, brake_s: 1, throttle_on_m: 600, full_throttle_m: 650, time_s: 20, resolution_m: 5 };
const ROUTES: Record<string, unknown> = {
  laps: { laps: [] },
  compare: { distance_m: along, a: A.channels, b: B.channels, delta_s: A.channels.time_s.map((t) => t * (82 / 80) - t), truncated: false, quality: "good" },
  track: { x: along.map((s) => ovalAt(s)[0]), y: along.map((s) => ovalAt(s)[1]) },
  circuit: oval(),
  corners: { corners: [{ numbers: [1], turns: [], apex_m: 557, start_m: 300, end_m: 850, a: side, b: { ...side, time_s: 20.5 }, delta_s: 0.5, reliable: true, notes: [] }] },
};
const REPLAY = "/replay/2024/5?session=Q&a=max_verstappen:12&b=leclerc:12";

async function mockReplay(page: Page, skip: string[] = []) {
  await page.route(/\/v1\/telemetry\/2024\/5\/Q\/[a-z]+/, (route) => {
    const url = new URL(route.request().url());
    const what = url.pathname.split("/").at(-1)!;
    if (skip.includes(what)) return route.fulfill({ status: 404, contentType: "application/problem+json", json: { title: "Not Found", status: 404, detail: "Not enough laps to draw this circuit" } });
    const json = what === "path" ? (url.searchParams.get("driver") === "leclerc" ? B : A).path : ROUTES[what];
    return route.fulfill({ json });
  });
}
const noWebGL = (page: Page) =>
  page.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, ...rest: unknown[]) {
      return kind.startsWith("webgl") ? null : (real as (...a: unknown[]) => RenderingContext | null).call(this, kind, ...rest);
    } as typeof real;
  });
const readout = (page: Page, key: string) => page.locator(`[data-h="${key}"]`).textContent();

test.use({ reducedMotion: "reduce" });
test.setTimeout(90_000);

test("the garage draws the car, and its parts explain themselves", async ({ page }) => {
  await page.goto("/garage");
  await expect(page.locator('[data-scene="ready"]')).toBeVisible({ timeout: 45_000 });
  await page.getByRole("button", { name: "Halo", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Halo" })).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => `${v.id} ${v.nodes[0]?.target.join(" ")}`)).toEqual([]);
});

test("the garage's words still work without WebGL", async ({ page }) => {
  await noWebGL(page);
  await page.goto("/garage");
  await expect(page.locator('[data-scene="unsupported"]')).toBeVisible();
  await page.getByRole("button", { name: "Halo", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Halo" })).toBeVisible();
});

test("map, 3D and readouts show the same moment", async ({ page }) => {
  await mockReplay(page);
  await page.goto(REPLAY);
  await expect(page.locator('[data-scene="ready"]')).toBeVisible({ timeout: 45_000 });
  await page.getByRole("slider", { name: "Replay position" }).fill("40000");
  await expect(page.getByTestId("replay-time")).toHaveText("40.000");
  await expect(page.getByTestId("replay-gap")).toHaveText("VER ahead by 1.000 s");
  expect(await readout(page, "time")).toBe("40.000");
  expect(await readout(page, "gap")).toBe("VER +1.000");
  await page.getByRole("button", { name: "2D map" }).click();
  await expect(page.getByTestId("track-car")).toHaveCount(2);
  await expect(page.getByTestId("replay-time")).toHaveText("40.000");

  await page.getByRole("button", { name: /Corner 1/ }).click();
  await page.getByRole("button", { name: "Watch it at quarter speed" }).click();
  await expect(page.getByRole("combobox", { name: "Speed" })).toHaveValue("0.25");
  await expect(page.locator('[data-scene="ready"]')).toBeVisible({ timeout: 45_000 });
});

test("number keys change the camera", async ({ page }) => {
  await mockReplay(page);
  await page.goto(REPLAY);
  await expect(page.locator('[data-scene="ready"]')).toBeVisible({ timeout: 45_000 });
  await page.getByRole("group", { name: "Lap replay" }).focus();
  await page.keyboard.press("2");
  await expect(page.getByRole("group", { name: "Camera" }).getByRole("button").nth(1)).toHaveAttribute("aria-pressed", "true");
});

test("the replay falls back to the map when the circuit is missing or WebGL is", async ({ page }) => {
  await mockReplay(page, ["circuit"]);
  await page.goto(REPLAY);
  await expect(page.getByText("No 3D view: Not enough laps to draw this circuit")).toBeVisible();
  await expect(page.getByRole("img", { name: "Track map" })).toBeVisible();
  await page.unrouteAll();

  await noWebGL(page);
  await mockReplay(page);
  await page.goto(REPLAY);
  await expect(page.getByText(/No 3D view/)).toBeVisible();
  await expect(page.getByRole("img", { name: "Track map" })).toBeVisible();
});
