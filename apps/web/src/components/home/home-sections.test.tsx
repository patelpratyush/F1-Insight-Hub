import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CarStill, ChampionHero, Explore, ServiceDown, TimingTower } from "./home-sections";

const leader = {
  driver: { code: "ANT", family_name: "Antonelli", given_name: "Andrea Kimi", id: "1", number: 12, ref: "antonelli" },
  team: { id: "t", name: "Mercedes", ref: "mercedes" },
  points: 442, wins: 10, position: 1, round: 23, season: 2026, updated_at: "",
};

describe("ChampionHero", () => {
  it("names the champion once the season is over", () => {
    render(<ChampionHero leader={leader} gap={101} rival="Verstappen" standing="champion" color="#27F4D2" />);
    expect(screen.getByText("2026 world champion")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Andrea Kimi\s*Antonelli/ })).toHaveAttribute("href", "/drivers/antonelli");
    expect(screen.getByText("+101")).toBeInTheDocument();
    expect(screen.getByText("Ahead of Verstappen")).toBeInTheDocument();
  });

  it("calls them the leader mid-season", () => {
    render(<ChampionHero leader={leader} gap={0} rival={null} standing="leading" color="#27F4D2" />);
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

describe("Explore", () => {
  it("leads to the latest race that can be replayed", () => {
    render(<Explore team="ferrari" latest={{ season: 2026, round: 23, race: "Abu Dhabi Grand Prix", session: "Q" }} />);
    expect(screen.getByRole("link", { name: /Replay a lap.*Abu Dhabi/ })).toHaveAttribute("href", "/replay/2026/23?session=Q");
    expect(screen.getByRole("link", { name: /Prediction against result/ })).toHaveAttribute("href", "/predictions/2026/23");
    expect(screen.getByRole("link", { name: /Walk round the car/ })).toHaveAttribute("href", "/garage");
  });
  it("still leads somewhere before any race has been run", () => {
    render(<Explore team={null} latest={null} />);
    expect(screen.getByRole("link", { name: /Replay a lap/ })).toHaveAttribute("href", "/replay");
    expect(screen.getByRole("link", { name: /Prediction against result/ })).toHaveAttribute("href", "/predictions");
  });
});

it("draws a team we have no picture for as the plain car", () => {
  const { container } = render(<><CarStill team="ferrari" /><CarStill team="brawn" /><CarStill team={null} /></>);
  expect([...container.querySelectorAll("img")].map((i) => i.getAttribute("src"))).toEqual(["/images/car/ferrari.webp", "/images/car/generic.webp", "/images/car/generic.webp"]);
});

it("calls an outage an outage", () => {
  render(<ServiceDown />);
  expect(screen.getByRole("status")).toHaveTextContent("Race data can't be reached right now");
});
