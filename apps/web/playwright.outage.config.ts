import base from "./playwright.config";

/**
 * The site with nothing behind it: no API and no database. Uses the ordinary build.
 *   pnpm build && pnpm e2e:outage
 * E2E_BROWSER=firefox or webkit runs it in another engine (nightly.yml does).
 */
const { webServer: _server, ...rest } = base;
const engine = process.env.E2E_BROWSER ?? "chromium";
const own = engine === "chromium" ? {} : { browserName: engine as "firefox" | "webkit", launchOptions: {} };
export default {
  ...rest,
  testDir: "./e2e-outage",
  use: { ...base.use, ...own, baseURL: "http://localhost:3100" },
  webServer: {
    command: "pnpm exec next start -p 3100",
    url: "http://localhost:3100/about",
    reuseExistingServer: false,
    timeout: 60_000,
    env: {
      API_BASE_URL: "http://localhost:9",
      AUTH_DATABASE_URL: "postgresql://nobody:nothing@localhost:9/none",
      BETTER_AUTH_URL: "http://localhost:3100",
      BETTER_AUTH_SECRET: "outage-tests-only-outage-tests-only",
    },
  },
};
