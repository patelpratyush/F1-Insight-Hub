import { describe, expect, it } from "vitest";
import { barWidth, gapToLeader, seasonStats, towerRows } from "./home";

const row = (code: string, team: string, points: number, wins = 0) => ({
  driver: { code, family_name: code, given_name: code, id: code, number: 1, ref: code.toLowerCase() },
  team: { id: team, name: team, ref: team.toLowerCase() },
  points, wins, position: 0, round: 23, season: 2026, updated_at: "",
});

describe("towerRows", () => {
  it("shows the leader's points and everyone else's gap, in team colour", () => {
    const rows = towerRows([row("ANT", "Mercedes", 442), row("VER", "Red_Bull", 341)], { mercedes: "#27F4D2" }, 10);
    expect(rows).toEqual([
      { pos: 1, code: "ANT", name: "ANT ANT", team: "Mercedes", color: "#27F4D2", gap: "442 pts", ref: "ant" },
      { pos: 2, code: "VER", name: "VER VER", team: "Red_Bull", color: "#8B909C", gap: "+101", ref: "ver" },
    ]);
  });

  it("keeps only the first n rows and handles no standings", () => {
    expect(towerRows([row("A", "X", 3), row("B", "X", 2), row("C", "X", 1)], {}, 2)).toHaveLength(2);
    expect(towerRows([], {}, 10)).toEqual([]);
  });
});

describe("seasonStats", () => {
  const race = (round: number, date: string, types: string[]) => ({
    round, race_date: date, season: 2026, name: `R${round}`, circuit: null, race_id: String(round), rules_version: 1,
    sessions: types.map((type) => ({ type, starts_at: `${date}T12:00:00Z`, status: "finished", openf1_session_key: null })),
  });

  it("counts races run, different winners and sprint weekends", () => {
    const stats = seasonStats(
      [race(1, "2026-03-08", ["Q", "R"]), race(2, "2026-03-15", ["SQ", "SPRINT", "Q", "R"]), race(3, "2027-01-01", ["Q", "R"])],
      [row("ANT", "M", 50, 1), row("VER", "R", 40, 1), row("RUS", "M", 30, 0)],
      new Date("2026-06-01T00:00:00Z"),
    );
    expect(stats).toEqual({ racesRun: 2, winners: 2, sprints: 1 });
  });
});

describe("barWidth", () => {
  it("scales against the leader and never goes below a visible sliver", () => {
    expect(barWidth(368, 736)).toBe("50%");
    expect(barWidth(0, 736)).toBe("1%");
    expect(barWidth(5, 0)).toBe("1%");
  });
});

describe("gapToLeader", () => {
  it("labels the leader and shows everyone else's deficit, fractions included", () => {
    expect(gapToLeader(423.5, 423.5)).toBe("Leader");
    expect(gapToLeader(400, 423.5)).toBe("+23.5");
  });
});
