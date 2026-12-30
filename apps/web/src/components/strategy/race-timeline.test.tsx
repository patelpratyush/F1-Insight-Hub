import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { RaceTimeline, type TimelineIn } from "./race-timeline";

const LAPS = 20;
const times = Array.from({ length: LAPS }, () => 90);
const run = (name: string, stop: number, loss: number) => {
  let t = 0;
  return {
    name, lap_time_s: times, tyre_age: times.map((_, i) => (i < stop ? i : i - stop)), stops: [{ lap: stop, loss_s: loss, under_safety_car: loss < 20 }],
    cumulative_s: times.map((v, i) => (t += v + (i + 1 === stop ? loss : 0))),
  };
};
const inputs: Omit<TimelineIn, "safety_car_lap"> = {
  season: null, round: null, total_laps: LAPS, pit_loss_s: 20, safety_car_probability: 0.3, wet: false, tyre_wear: 1, fuel_effect_s: 0.03,
  strategies: ["Early", "Late"].map((name, i) => ({ name, stints: [{ compound: "SOFT", laps: i ? 15 : 5 }, { compound: "HARD", laps: i ? 5 : 15 }] })),
};
const answer = { strategies: [run("Early", 5, 20), run("Late", 15, 12)], tyres: [{ compound: "SOFT", base_delta_s: 0, deg_per_lap_s: 0.1, cliff_lap: 10 }, { compound: "HARD", base_delta_s: 1, deg_per_lap_s: 0, cliff_lap: null }] };
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
afterEach(() => vi.unstubAllGlobals());

const lapTo = (n: number) => fireEvent.change(screen.getByRole("slider", { name: "Lap" }), { target: { value: String(n) } });
const rowOf = (name: string) => screen.getByRole("row", { name: new RegExp(`^${name}`) });

describe("RaceTimeline", () => {
  it("shows every strategy at the chosen lap", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => json(answer)));
    render(<RaceTimeline apiBaseUrl="http://api.test" inputs={inputs} />);
    await screen.findByRole("heading", { name: "The race lap by lap" });
    lapTo(12);
    expect(within(rowOf("Late")).getByText(/Soft, 12 laps/)).toBeInTheDocument();
    expect(within(rowOf("Late")).getByText(/120% \(worn out\)/)).toBeInTheDocument();
    expect(within(rowOf("Late")).getByText("−20.0 s")).toBeInTheDocument();
    expect(within(rowOf("Early")).getByText(/Hard, 7 laps/)).toBeInTheDocument();
    lapTo(15);
    expect(within(rowOf("Late")).getByText("pits, +12.0")).toBeInTheDocument();
  });

  it("asks again with the safety car the reader placed", async () => {
    const fetch = vi.fn<(r: Request) => Promise<Response>>(async () => json(answer));
    vi.stubGlobal("fetch", fetch);
    render(<RaceTimeline apiBaseUrl="http://api.test" inputs={inputs} />);
    fireEvent.change(await screen.findByRole("combobox", { name: /Safety car on lap/ }), { target: { value: "5" } });
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(await fetch.mock.calls[1]![0].json()).toMatchObject({ safety_car_lap: 5 });
  });

  it("doesn't ask about a strategy that breaks the rules, and says so quietly when the service fails", async () => {
    const fetch = vi.fn(async () => json({}, 500));
    vi.stubGlobal("fetch", fetch);
    const { rerender } = render(<RaceTimeline apiBaseUrl="http://api.test" inputs={{ ...inputs, total_laps: 30 }} />);
    await new Promise((r) => setTimeout(r, 350));
    expect(fetch).not.toHaveBeenCalled();
    rerender(<RaceTimeline apiBaseUrl="http://api.test" inputs={inputs} />);
    expect(await screen.findByText(/isn't available right now/)).toBeInTheDocument();
  });
});
