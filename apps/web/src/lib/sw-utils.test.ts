import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

// public/sw-utils.js is plain JS for importScripts(); evaluate it the way the worker would.
const src = readFileSync(path.resolve(__dirname, "../../public/sw-utils.js"), "utf8");
const mod: { exports: { isSameOrigin?: (url: unknown, origin: string) => boolean } } = { exports: {} };
new Function("module", src)(mod);
const isSameOrigin = mod.exports.isSameOrigin!;
const ORIGIN = "https://f1hub.example";

describe("isSameOrigin", () => {
  it("accepts relative and same-origin urls", () => {
    expect(isSameOrigin("/races/2025/8", ORIGIN)).toBe(true);
    expect(isSameOrigin("https://f1hub.example/news", ORIGIN)).toBe(true);
  });
  it.each(["https://evil.example/x", "//evil.example", "javascript:alert(1)", "http://f1hub.example/", 42, undefined])(
    "rejects %s",
    (url) => expect(isSameOrigin(url, ORIGIN)).toBe(false),
  );
});
