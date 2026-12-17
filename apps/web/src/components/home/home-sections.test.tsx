import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChampionHero, TimingTower } from "./home-sections";

const leader = {
  driver: { code: "ANT", family_name: "Antonelli", given_name: "Andrea Kimi", id: "1", number: 12, ref: "antonelli" },
  team: { id: "t", name: "Mercedes", ref: "mercedes" },
  points: 442, wins: 10, position: 1, round: 23, season: 2026, updated_at: "",
};

describe("ChampionHero", () => {
  it("names the champion once the season is over", () => {
    render(<ChampionHero leader={leader} gap={101} rival="Verstappen" complete color="#27F4D2" />);
    expect(screen.getByText("2026 world champion")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Andrea Kimi\s*Antonelli/ })).toHaveAttribute("href", "/drivers/antonelli");
    expect(screen.getByText("+101")).toBeInTheDocument();
    expect(screen.getByText("Ahead of Verstappen")).toBeInTheDocument();
  });

  it("calls them the leader mid-season", () => {
    render(<ChampionHero leader={leader} gap={0} rival={null} complete={false} color="#27F4D2" />);
    expect(screen.getByText("Leading the 2026 championship")).toBeInTheDocument();
    expect(screen.queryByText(/Ahead of/)).toBeNull();
  });
});

describe("TimingTower", () => {
  it("links each row to the driver and keeps the full name for screen readers", () => {
    render(
      <TimingTower
        title="Final drivers' standings"
        total={22}
        rows={[{ pos: 1, code: "ANT", name: "Andrea Kimi Antonelli", team: "Mercedes", color: "#27F4D2", gap: "442 pts", ref: "antonelli" }]}
      />,
    );
    expect(screen.getByRole("link", { name: /Andrea Kimi Antonelli/ })).toHaveAttribute("href", "/drivers/antonelli");
    expect(screen.getByRole("link", { name: "All 22 drivers" })).toHaveAttribute("href", "/standings");
  });
});
