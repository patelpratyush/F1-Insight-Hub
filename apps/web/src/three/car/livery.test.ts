import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { contrastLivery, liveryFor, luminance, NEUTRAL_TEAM_COLOR } from "./livery";

const ratio = (a: string, b: string) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
};
const TEAMS = ["mclaren", "red_bull", "ferrari", "mercedes", "aston_martin", "alpine", "williams", "rb", "sauber", "haas", "audi", "cadillac"];

describe("liveryFor", () => {
  it("uses the API's colour for a team it has never heard of", () => {
    expect(liveryFor("new_team", "#123456")).toMatchObject({ primary: "#123456", ink: "#ffffff" });
    expect(liveryFor("new_team", "#fff000").ink).toBe("#121417");
  });
  it("falls back to grey when the colour is missing or malformed", () => {
    for (const bad of [null, undefined, "", "red", "#12"]) expect(liveryFor(null, bad).primary).toBe(NEUTRAL_TEAM_COLOR);
  });
  it.each(TEAMS)("keeps the race number readable on %s, in both schemes", (team) => {
    const livery = liveryFor(team, "#ff8000");
    expect(ratio(livery.ink, livery.primary)).toBeGreaterThan(3);
    const other = contrastLivery(livery);
    expect(ratio(other.ink, other.primary)).toBeGreaterThan(3);
    expect(other.primary).not.toBe(livery.primary);
  });
  it.each([...TEAMS, "generic"])("has a still for %s", (team) => expect([".webp", "-560.webp"].every((end) => existsSync(`public/images/car/${team}${end}`))).toBe(true));
});
