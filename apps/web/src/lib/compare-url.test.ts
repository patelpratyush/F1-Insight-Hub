import { describe, expect, it } from "vitest";
import { buildCompare, nextSelection, parseCompare } from "./compare-url";

const q = (s: string) => new URLSearchParams(s);

describe("parseCompare", () => {
  it("parses two lap refs", () => {
    expect(parseCompare(q("a=norris:12&b=max_verstappen:3"))).toEqual({
      a: { driver: "norris", lap: 12 },
      b: { driver: "max_verstappen", lap: 3 },
    });
  });
  it.each(["nor", "nor:x", ":3", "nor:3:4", "nor:-1", "nor:0", "NOR:3", "n:3", "nor:1000", ""])(
    "rejects malformed ref %j",
    (raw) => {
      expect(parseCompare(q(`a=${encodeURIComponent(raw)}`)).a).toBeNull();
    },
  );
  it("returns nulls when absent", () => {
    expect(parseCompare(q(""))).toEqual({ a: null, b: null });
  });
  it("round-trips through buildCompare", () => {
    const sel = { a: { driver: "norris", lap: 12 }, b: { driver: "max_verstappen", lap: 9 } };
    const built = buildCompare(sel.a, sel.b);
    expect(built).toBe("a=norris:12&b=max_verstappen:9");
    expect(parseCompare(q(built))).toEqual(sel);
  });
  it("builds with one side missing", () => {
    expect(buildCompare(null, { driver: "norris", lap: 1 })).toBe("b=norris:1");
    expect(buildCompare(null, null)).toBe("");
  });
});

describe("nextSelection", () => {
  const nor = { driver: "norris", lap: 12 };
  const ver = { driver: "max_verstappen", lap: 12 };
  const lec = { driver: "leclerc", lap: 5 };
  it("fills a, then b, then replaces b", () => {
    const s1 = nextSelection({ a: null, b: null }, nor);
    expect(s1).toEqual({ a: nor, b: null });
    const s2 = nextSelection(s1, ver);
    expect(s2).toEqual({ a: nor, b: ver });
    expect(nextSelection(s2, lec)).toEqual({ a: nor, b: lec });
  });
  it("deselects a lap that is already selected", () => {
    expect(nextSelection({ a: nor, b: ver }, { ...nor })).toEqual({ a: null, b: ver });
    expect(nextSelection({ a: nor, b: ver }, { ...ver })).toEqual({ a: nor, b: null });
  });
  it("fills a when only b is set", () => {
    expect(nextSelection({ a: null, b: ver }, nor)).toEqual({ a: nor, b: ver });
  });
});
