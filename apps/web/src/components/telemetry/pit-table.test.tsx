import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { DriverStrategy } from "@f1/contract";
import { PitTable } from "./pit-table";

const driver = (ref: string, pit_stops: DriverStrategy["pit_stops"]): DriverStrategy => ({
  driver: { id: ref, ref, code: null, given_name: "A", family_name: ref, number: null },
  stints: [],
  pit_stops,
});

describe("PitTable", () => {
  it("sorts stops by duration, unknown durations last, and highlights the fastest", () => {
    render(
      <PitTable
        drivers={[
          driver("slow", [{ lap: 20, duration_ms: 25100 }, { lap: 30, duration_ms: null }]),
          driver("quick", [{ lap: 18, duration_ms: 21950 }]),
          driver("none", []),
        ]}
      />,
    );
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "A quick1822.0 sFastest",
      "A slow2025.1 s",
      "A slow30—",
    ]);
    expect(rows[0]).toHaveClass("text-timing-purple");
    expect(rows[1]).not.toHaveClass("text-timing-purple");
  });

  it("renders an empty state when there are no stops", () => {
    render(<PitTable drivers={[driver("none", [])]} />);
    expect(screen.getByText("No pit stops recorded")).toBeInTheDocument();
  });
});
