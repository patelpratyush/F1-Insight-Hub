import { fireEvent, render, screen, within } from "@testing-library/react";
import { forgetAnswers } from "@/lib/browser-api";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { components } from "@f1/contract";
import { PredictionTable, PredictionView } from "./prediction-table";

type Row = components["schemas"]["DriverPredictionOut"];

const row = (code: string, over: Partial<Row> = {}): Row => ({
  driver: { id: code, ref: code.toLowerCase(), code, given_name: "Given", family_name: code, number: 1 },
  team_ref: "mclaren", grid: 1, win_prob: 0.25, podium_prob: 0.6, points_prob: 0.9,
  expected_position: 2.4, position_ci95: [1, 6], dnf_prob: 0.05, ...over,
});

const drivers = [
  row("NOR"),
  row("VER", { grid: 2, win_prob: 1, podium_prob: 1, points_prob: 1, expected_position: 1, position_ci95: [1, 1], dnf_prob: 0 }),
  row("SAR", { grid: 3, win_prob: 0, podium_prob: 0, points_prob: 0, expected_position: 3, position_ci95: [2, 3], dnf_prob: 0 }),
];

describe("PredictionTable", () => {
  it("renders probabilities with one decimal and no sum row", () => {
    render(<PredictionTable drivers={drivers} colors={{}} />);
    const nor = screen.getByRole("row", { name: /NOR/ });
    expect(within(nor).getByText("25.0%")).toBeInTheDocument();
    expect(within(nor).getByText("60.0%")).toBeInTheDocument();
    expect(within(nor).getByText("5.0%")).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(drivers.length + 1); // header + drivers, nothing else
    expect(screen.queryByText(/total|sum/i)).not.toBeInTheDocument();
  });

  it("renders 0% and 100% without NaN", () => {
    const { container } = render(<PredictionTable drivers={drivers} colors={{}} />);
    expect(within(screen.getByRole("row", { name: /VER/ })).getAllByText("100.0%").length).toBeGreaterThan(0);
    expect(within(screen.getByRole("row", { name: /SAR/ })).getAllByText("0.0%").length).toBeGreaterThan(0);
    expect(container.innerHTML).not.toContain("NaN");
  });

  it("sorts by a column header and reports aria-sort", () => {
    render(<PredictionTable drivers={drivers} colors={{}} />);
    const header = screen.getByRole("columnheader", { name: /Win/ });
    fireEvent.click(within(header).getByRole("button"));
    expect(header).toHaveAttribute("aria-sort", "descending");
    expect(screen.getAllByRole("row")[1]).toHaveAccessibleName(/VER/);
    fireEvent.click(within(header).getByRole("button"));
    expect(header).toHaveAttribute("aria-sort", "ascending");
    expect(screen.getAllByRole("row")[1]).toHaveAccessibleName(/SAR/);
  });
});

describe("PredictionView", () => {
  afterEach(() => void (vi.unstubAllGlobals(), forgetAnswers()));

  it("says so when the prediction was worked out after the race", async () => {
    const run = { id: "r", season: 2026, round: 5, model_version: "1.2.0", created_at: "2026-05-04T10:00:00Z", grid_source: "official", drivers: [] };
    vi.stubGlobal("fetch", vi.fn(async (input: Request) => {
      const found = input.url.endsWith("/predictions/2026/5");
      return new Response(JSON.stringify(found ? run : { title: "Not Found", status: 404 }), { status: found ? 200 : 404, headers: { "Content-Type": "application/problem+json" } });
    }));
    const { rerender } = render(<PredictionView apiBaseUrl="http://api.test" season={2026} round={5} raceStart="2026-05-03T13:00:00Z" />);
    expect(await screen.findByText(/Worked out after the race/)).toBeInTheDocument();
    rerender(<PredictionView apiBaseUrl="http://api.test" season={2026} round={5} raceStart="2026-05-05T13:00:00Z" />);
    expect(screen.queryByText(/Worked out after the race/)).not.toBeInTheDocument();
  });

  it("shows the publish note, not an error, when there is no run yet", async () => {
    const problem = { type: "about:blank", title: "Not Found", status: 404, detail: "No prediction run" };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(problem), { status: 404, headers: { "Content-Type": "application/problem+json" } })));
    render(<PredictionView apiBaseUrl="http://api.test" season={2026} round={5} />);
    expect(await screen.findByText("Predictions are published after qualifying")).toBeInTheDocument();
    expect(screen.queryByText(/couldn't|error/i)).not.toBeInTheDocument();
  });
});
