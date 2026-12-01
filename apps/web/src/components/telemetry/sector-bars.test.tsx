import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { TelemetryLap } from "@f1/contract";
import { SectorBars } from "./sector-bars";

const lap = (code: string, over: Partial<TelemetryLap> = {}): TelemetryLap => ({
  driver: { id: code, ref: code.toLowerCase(), code, given_name: "G", family_name: code, number: 1 },
  lap_number: 12, lap_time_ms: 90000, sectors_ms: [30000, 29500, 30500],
  sector_colors: ["purple", "green", "yellow"], valid: true, compound: "SOFT", pit_in: false, pit_out: false,
  ...over,
});

describe("SectorBars", () => {
  it("shows three coloured bars with sector times per driver", () => {
    render(<SectorBars a={lap("NOR")} b={lap("VER", { sectors_ms: [30100, null, 30000], sector_colors: ["yellow", "none", "purple"] })} />);
    const fig = screen.getByRole("figure", { name: "Sector times" });
    const nor = within(fig).getByRole("listitem", { name: "NOR sectors" });
    const bars = within(nor).getAllByRole("img");
    expect(bars).toHaveLength(3);
    expect(bars[0]).toHaveAccessibleName("Sector 1 30.000 purple");
    expect(bars[0]).toHaveClass("bg-timing-purple");
    expect(bars[1]).toHaveClass("bg-timing-green");
    expect(bars[2]).toHaveClass("bg-timing-yellow");
    expect(within(nor).getByText("29.500")).toBeInTheDocument();
    const ver = within(fig).getByRole("listitem", { name: "VER sectors" });
    expect(within(ver).getAllByRole("img")[1]).toHaveAccessibleName("Sector 2 — none");
  });
});
