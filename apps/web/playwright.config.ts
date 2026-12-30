import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    // The 3D specs need WebGL, which a machine without a GPU only gets in software and only when asked.
    launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] },
  },
  webServer: process.env.E2E_BASE_URL ? undefined : {
    command: "pnpm start", url: "http://localhost:3000", reuseExistingServer: true, timeout: 120_000,
  },
});
