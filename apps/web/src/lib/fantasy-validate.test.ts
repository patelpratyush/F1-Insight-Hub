import { describe, expect, it } from "vitest";
import { formatPrice, teamCost, validateTeamClient, type PriceBook } from "./fantasy-validate";

const prices: PriceBook = {
  drivers: ["d1", "d2", "d3", "d4", "d5", "d6"].map((ref) => ({ ref, name: ref.toUpperCase(), price: ref === "d6" ? 151 : 150 })),
  constructors: [
    { ref: "c1", name: "C1", price: 125 },
    { ref: "c2", name: "C2", price: 125 },
  ],
};
const ok = { driverRefs: ["d1", "d2", "d3", "d4", "d5"], constructorRefs: ["c1", "c2"], captainRef: "d1" };
const codes = (sel: typeof ok | Record<string, unknown>) =>
  validateTeamClient({ ...ok, ...sel }, prices, 1000).map((i) => i.code);

describe("validateTeamClient", () => {
  it("accepts a team exactly at budget", () => {
    expect(teamCost(ok, prices)).toBe(1000);
    expect(codes(ok)).toEqual([]);
  });
  it("mirrors the server's codes", () => {
    expect(codes({ driverRefs: ["d1", "d2", "d3", "d4"] })).toContain("WRONG_DRIVER_COUNT");
    expect(codes({ constructorRefs: ["c1"] })).toContain("WRONG_CONSTRUCTOR_COUNT");
    expect(codes({ driverRefs: ["d1", "d1", "d3", "d4", "d5"] })).toContain("DUPLICATE_PICK");
    expect(codes({ driverRefs: ["d1", "d2", "d3", "d4", "zz"] })).toContain("UNKNOWN_DRIVER");
    expect(codes({ constructorRefs: ["c1", "zz"] })).toContain("UNKNOWN_CONSTRUCTOR");
    expect(codes({ captainRef: "d6" })).toContain("CAPTAIN_NOT_IN_TEAM");
    expect(codes({ captainRef: null })).toContain("CAPTAIN_NOT_IN_TEAM");
    expect(codes({ driverRefs: ["d1", "d2", "d3", "d4", "d6"] })).toEqual(["OVER_BUDGET"]);
  });
  it("formats tenths of a million", () => {
    expect(formatPrice(305)).toBe("30.5M");
    expect(formatPrice(-5)).toBe("-0.5M");
  });
});
