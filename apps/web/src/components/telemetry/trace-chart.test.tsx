import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { TelemetryCompare } from "@f1/contract";
import { DeltaChart } from "./delta-chart";
import { TraceChart } from "./trace-chart";

// jsdom has no canvas 2D context, so stand in for uPlot: record options, mount a canvas.
const made: { opts: { series: { label?: string; dash?: number[]; stroke?: string }[] } }[] = [];
vi.mock("uplot", () => {
  class FakeUPlot {
    static paths = { stepped: () => () => null };
    opts: unknown;
    constructor(opts: never, _data: unknown, target: HTMLElement) {
      this.opts = opts;
      made.push(this as never);
      target.appendChild(document.createElement("canvas"));
    }
    setSize() {}
    destroy() {}
  }
  return { default: FakeUPlot };
});

const channels = (speed: number[]) => ({
  time_s: speed.map((_, i) => i), speed_kph: speed, throttle_pct: speed.map(() => 100),
  brake: speed.map(() => false), gear: speed.map(() => 7), rpm: speed.map(() => 11000),
});
const data: TelemetryCompare = {
  distance_m: [0, 10, 20], a: channels([200, 210, 220]), b: channels([199, 208, 221]),
  delta_s: [0, 0.05, 0.2], truncated: false, quality: "good",
};
const empty: TelemetryCompare = { ...data, distance_m: [], a: channels([]), b: channels([]), delta_s: [] };
const labels: [string, string] = ["NOR", "VER"];

beforeEach(() => { made.length = 0; });

describe("TraceChart", () => {
  it("renders a canvas inside a figure with an accessible name", async () => {
    render(<TraceChart channel="speed_kph" data={data} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    const fig = screen.getByRole("figure", { name: /speed/i });
    await waitFor(() => expect(fig.querySelector("canvas")).not.toBeNull());
    expect(fig).toHaveAttribute("data-cursor-index");
  });
  it("lists the values in a table behind a toggle", async () => {
    render(<TraceChart channel="speed_kph" data={data} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "View as table" }));
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "NOR" })).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: "10 m 210 208" })).toBeInTheDocument();
  });
  it("dashes the second driver only when both share a team colour", async () => {
    const { unmount } = render(<TraceChart channel="speed_kph" data={data} syncKey="t" colors={["#3671C6", "#3671C6"]} labels={labels} />);
    await waitFor(() => expect(made).toHaveLength(1));
    const [, a, b] = made[0]!.opts.series;
    expect(a!.dash).toBeUndefined();
    expect(b!.dash).toEqual(expect.any(Array));
    expect(b!.stroke).toBe("#3671C6");
    unmount();
    render(<TraceChart channel="speed_kph" data={data} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    await waitFor(() => expect(made).toHaveLength(2));
    expect(made[1]!.opts.series[2]!.dash).toBeUndefined();
  });
  it("explains an empty lap instead of drawing a blank chart", () => {
    render(<TraceChart channel="speed_kph" data={empty} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    expect(screen.getByText(/no telemetry samples/i)).toBeInTheDocument();
    expect(document.querySelector("canvas")).toBeNull();
  });
});

describe("DeltaChart", () => {
  it("names the driver ahead at the line (positive delta = A ahead)", async () => {
    render(<DeltaChart delta={data.delta_s} distance={data.distance_m} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    expect(screen.getByText("NOR ahead by 0.200 s")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("figure", { name: /delta/i }).querySelector("canvas")).not.toBeNull());
    render(<DeltaChart delta={[0, -0.1]} distance={[0, 10]} syncKey="t" colors={["#FF8000", "#3671C6"]} labels={labels} />);
    expect(screen.getByText("VER ahead by 0.100 s")).toBeInTheDocument();
  });
});
