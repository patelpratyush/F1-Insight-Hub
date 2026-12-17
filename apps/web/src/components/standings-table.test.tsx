import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { DriverStanding } from "@f1/contract";
import { StandingsTable } from "./standings-table";

const row = (over: Partial<DriverStanding> = {}): DriverStanding => ({
  position: 1, points: 423.5, wins: 7, season: 2025, round: 24, updated_at: "2026-10-29T12:00:00Z",
  driver: { id: "d1", ref: "norris", code: "NOR", given_name: "Lando", family_name: "Norris", number: 4 },
  team: { id: "t1", ref: "mclaren", name: "McLaren" }, ...over,
});

describe("StandingsTable", () => {
  it("renders fractional points exactly", () => {
    render(<StandingsTable rows={[row()]} />);
    expect(screen.getByText("423.5")).toBeInTheDocument();
  });
  it("shows each driver's gap to the leader as table rows", () => {
    const second = row({ position: 2, points: 400, driver: { id: "d2", ref: "piastri", code: "PIA", given_name: "Oscar", family_name: "Piastri", number: 81 } });
    render(<StandingsTable rows={[row(), second]} colors={{ mclaren: "#FF8000" }} />);
    expect(screen.getAllByRole("row")).toHaveLength(3);
    expect(screen.getByText("Leader")).toBeInTheDocument();
    expect(screen.getByText("+23.5")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Oscar Piastri/ })).toHaveAttribute("href", "/drivers/piastri");
  });
  it("renders an empty state", () => {
    render(<StandingsTable rows={[]} />);
    expect(screen.getByText(/no standings/i)).toBeInTheDocument();
  });
  it("falls back to family name when code is missing", () => {
    render(<StandingsTable rows={[row({ driver: { id: "d", ref: "zed", code: null, given_name: "A", family_name: "Zed", number: null } })]} />);
    expect(screen.getByText("ZED")).toBeInTheDocument();
  });
});
