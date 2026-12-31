import { expect, it, vi } from "vitest";

vi.stubEnv("AUTH_DATABASE_URL", "");
const { readEnv } = await import("./env");

it("runs with nothing configured, without a secret anyone could know", () => {
  const a = readEnv({ BETTER_AUTH_SECRET: "", BETTER_AUTH_URL: "" });
  expect(a.AUTH_DATABASE_URL).toBe("");
  expect(a.BETTER_AUTH_SECRET.length).toBeGreaterThan(60);
  expect(readEnv({}).BETTER_AUTH_SECRET).not.toBe(a.BETTER_AUTH_SECRET);
  expect(readEnv({ BETTER_AUTH_URL: "https://site.test" }).BETTER_AUTH_URL).toBe("https://site.test"); // page links use it
});

it("refuses accounts without their own secret", () => {
  const db = { AUTH_DATABASE_URL: "postgresql://x/y", BETTER_AUTH_URL: "https://site.test" };
  expect(() => readEnv(db)).toThrow("BETTER_AUTH_SECRET");
  expect(readEnv({ ...db, BETTER_AUTH_SECRET: "s".repeat(32) }).BETTER_AUTH_SECRET).toBe("s".repeat(32));
});

it("takes the api's address with or without a slash at the end", () => {
  for (const url of ["https://api.test", "https://api.test/"]) expect(readEnv({ API_BASE_URL: url }).API_BASE_URL).toBe("https://api.test");
});
