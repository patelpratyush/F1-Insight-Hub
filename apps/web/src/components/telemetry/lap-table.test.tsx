import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TelemetryLap } from "@f1/contract";
import { LapTable } from "./lap-table";

const nor = { id: "d1", ref: "norris", code: "NOR", given_name: "Lando", family_name: "Norris", number: 4 };
const lap = (over: Partial<TelemetryLap> = {}): TelemetryLap => ({
  driver: nor, lap_number: 12, lap_time_ms: 90000, sectors_ms: [30000, 30000, 30000],
  sector_colors: ["purple", "green", "yellow"], valid: true, compound: "SOFT", pit_in: false, pit_out: false,
  ...over,
});
const laps = [
  lap(),
  lap({ lap_number: 13, lap_time_ms: 89500 }),
  lap({ lap_number: 14, lap_time_ms: 99000, valid: false, pit_out: true }),
  lap({ lap_number: 15, lap_time_ms: 88000, valid: false }), // faster but not comparable
];
const none = { a: null, b: null };

const row = (n: number) => screen.getByRole("row", { name: new RegExp(`Lap ${n}\\b`) });

describe("LapTable", () => {
  it("disables invalid laps with a reason and ignores clicks on them", () => {
    const onSelect = vi.fn();
    render(<LapTable laps={laps} selected={none} onSelect={onSelect} />);
    expect(row(14)).toHaveAttribute("aria-disabled", "true");
    expect(row(14)).toHaveAttribute("title", "Out lap");
    expect(row(15)).toHaveAttribute("title", expect.stringMatching(/no telemetry/i));
    fireEvent.click(row(14));
    fireEvent.keyDown(row(15), { key: "Enter" });
    expect(onSelect).not.toHaveBeenCalled();
  });
  it("marks the fastest valid lap per driver as Best", () => {
    render(<LapTable laps={laps} selected={none} onSelect={() => {}} />);
    expect(within(row(13)).getByText("Best")).toBeInTheDocument();
    expect(screen.getAllByText("Best")).toHaveLength(1);
  });
  it("selects with click, Enter and Space", () => {
    const onSelect = vi.fn();
    render(<LapTable laps={laps} selected={none} onSelect={onSelect} />);
    fireEvent.click(row(12));
    fireEvent.keyDown(row(13), { key: "Enter" });
    fireEvent.keyDown(row(12), { key: " " });
    expect(onSelect.mock.calls).toEqual([
      [{ driver: "norris", lap: 12 }],
      [{ driver: "norris", lap: 13 }],
      [{ driver: "norris", lap: 12 }],
    ]);
  });
  it("shows the lap time, sector pills, compound and which side is selected", () => {
    render(<LapTable laps={laps} selected={{ a: { driver: "norris", lap: 12 }, b: null }} onSelect={() => {}} />);
    const r = row(12);
    expect(r).toHaveAttribute("aria-selected", "true");
    expect(within(r).getByText("1:30.000")).toBeInTheDocument();
    expect(within(r).getByLabelText("SOFT tyre")).toBeInTheDocument();
    expect(within(r).getByLabelText("Sector 1 purple")).toBeInTheDocument();
    expect(within(r).getByText("A")).toBeInTheDocument();
  });
  it("renders an empty state", () => {
    render(<LapTable laps={[]} selected={none} onSelect={() => {}} />);
    expect(screen.getByText(/no laps/i)).toBeInTheDocument();
  });
});
