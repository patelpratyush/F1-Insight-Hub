import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { DriverStrategy } from "@f1/contract";
import { StintTimeline } from "./stint-timeline";

const driver = (ref: string, over: Partial<DriverStrategy> = {}): DriverStrategy => ({
  driver: { id: ref, ref, code: ref.slice(0, 3).toUpperCase(), given_name: "A", family_name: ref, number: 1 },
  stints: [],
  pit_stops: [],
  ...over,
});

describe("StintTimeline", () => {
  it("draws a driver with zero stops as one full-length stint and no pit markers", () => {
    render(
      <StintTimeline
        totalLaps={50}
        drivers={[driver("norris", { stints: [{ n: 1, compound: "HARD", lap_start: 1, lap_end: 50, laps: 50 }] })]}
      />,
    );
    const row = screen.getByRole("list", { name: "norris stints" });
    const bar = within(row).getByText("Stint 1: HARD, laps 1–50 (50 laps)").parentElement!;
    expect(bar).toHaveStyle({ left: "0%", width: "100%" });
    expect(bar).toHaveClass("bg-carbon-50");
    expect(screen.queryByText(/Pit stop/)).not.toBeInTheDocument();
  });

  it("colours a wet race's intermediate-to-slick change and marks the stop", () => {
    render(
      <StintTimeline
        totalLaps={40}
        drivers={[
          driver("alonso", {
            stints: [
              { n: 1, compound: "INTERMEDIATE", lap_start: 1, lap_end: 10, laps: 10 },
              { n: 2, compound: "SOFT", lap_start: 11, lap_end: 40, laps: 30 },
            ],
            pit_stops: [{ lap: 10, duration_ms: 22400 }],
          }),
        ]}
      />,
    );
    expect(screen.getByText("Stint 1: INTERMEDIATE, laps 1–10 (10 laps)").parentElement).toHaveClass("bg-timing-green");
    const soft = screen.getByText("Stint 2: SOFT, laps 11–40 (30 laps)").parentElement!;
    expect(soft).toHaveClass("bg-brand");
    expect(soft).toHaveStyle({ left: "25%", width: "75%" });
    expect(screen.getByText("Pit stop lap 10, 22.4 s")).toBeInTheDocument();
  });

  it("renders an unknown compound in neutral grey", () => {
    render(
      <StintTimeline
        totalLaps={10}
        drivers={[driver("piastri", { stints: [{ n: 1, compound: "UNKNOWN", lap_start: 1, lap_end: 10, laps: 10 }] })]}
      />,
    );
    expect(screen.getByText("Stint 1: UNKNOWN, laps 1–10 (10 laps)").parentElement).toHaveClass("bg-carbon-500");
  });

  it("shows an empty state without data", () => {
    render(<StintTimeline totalLaps={0} drivers={[]} />);
    expect(screen.getByText("Strategy data not available yet")).toBeInTheDocument();
  });
});
