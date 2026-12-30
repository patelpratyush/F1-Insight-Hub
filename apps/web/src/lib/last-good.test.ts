import { describe, expect, it } from "vitest";
import { keepLastGood } from "./last-good";

describe("keepLastGood", () => {
  it("refuses to replace a good page with an empty one", () => expect(() => keepLastGood(true, undefined, "production")).toThrow(/last good page/));
  it("lets the build, development and a healthy refresh through", () => {
    expect(() => keepLastGood(true, "phase-production-build", "production")).not.toThrow();
    expect(() => keepLastGood(true, undefined, "development")).not.toThrow();
    expect(() => keepLastGood(false, undefined, "production")).not.toThrow();
  });
});
