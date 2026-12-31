// node tools/car/stills/stills.cjs OUT_DIR TEAM[:RRGGBB] ... : one transparent PNG per team from the running dev server.
const { chromium } = require("playwright");
const { join } = require("node:path");
(async () => {
  const [out, ...teams] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const context = await browser.newContext({ viewport: { width: 1200, height: 560 } });
  await context.addInitScript(() => localStorage.setItem("f1:3d-quality", "high"));
  const page = await context.newPage();
  for (const spec of teams) {
    const [team, color] = spec.split(":");
    await page.goto(`http://localhost:3000/still?team=${team}${color ? `&color=${color}` : ""}`);
    await page.waitForSelector('[data-scene="ready"]', { timeout: 60_000 });
    await page.waitForTimeout(600);
    await page.screenshot({ path: join(out, `${team}.png`), omitBackground: true });
    console.log(team);
  }
  await browser.close();
})();
