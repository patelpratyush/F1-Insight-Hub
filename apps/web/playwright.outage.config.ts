import base from "./playwright.config";

/**
 * The site with nothing behind it: no API and no database, once unreachable and once never configured; and once
 * with an API that breaks in every way we know of (fake-api.mjs). Uses the ordinary build.
 *   pnpm build && pnpm e2e:outage
 * E2E_BROWSER=firefox or webkit runs it in another engine (nightly.yml does).
 */
const { webServer: _server, ...rest } = base;
const engine = process.env.E2E_BROWSER ?? "chromium";
const own = engine === "chromium" ? {} : { browserName: engine as "firefox" | "webkit", launchOptions: {} };
const server = (port: number, env: Record<string, string>) => ({
  command: `pnpm exec next start -p ${port}`,
  url: `http://localhost:${port}/about`,
  reuseExistingServer: false,
  timeout: 60_000,
  env: { API_BASE_URL: "http://localhost:9", ...env },
});
export default {
  ...rest,
  testDir: "./e2e-outage",
  use: { ...base.use, ...own, baseURL: "http://localhost:3100" },
  webServer: [
    // The hosts it was set up for no longer answer.
    server(3100, {
      AUTH_DATABASE_URL: "postgresql://nobody:nothing@localhost:9/none",
      BETTER_AUTH_URL: "http://localhost:3100",
      BETTER_AUTH_SECRET: "outage-tests-only-outage-tests-only",
    }),
    // It was never set up: not one credential.
    server(3101, { AUTH_DATABASE_URL: "", BETTER_AUTH_URL: "", BETTER_AUTH_SECRET: "", INTERNAL_PROXY_SECRET: "" }),
    { command: "node e2e-outage/fake-api.mjs", url: "http://localhost:9100/healthz", reuseExistingServer: false },
    server(3102, { API_BASE_URL: "http://localhost:9100", AUTH_DATABASE_URL: "", BETTER_AUTH_URL: "", BETTER_AUTH_SECRET: "", INTERNAL_PROXY_SECRET: "" }),
  ],
};
