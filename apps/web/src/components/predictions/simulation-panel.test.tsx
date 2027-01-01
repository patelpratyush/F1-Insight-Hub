import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { forgetAnswers } from "@/lib/browser-api";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { GridDriver } from "@/lib/grid";
import type { Simulation } from "@/lib/prediction-order";
import { SimulationPanel } from "./simulation-panel";
import { summary, WhyPanel, type Explanation } from "./why-panel";

const cars: GridDriver[] = ["ann", "bob"].map((ref, i) => ({ ref, code: ref.toUpperCase(), name: ref === "ann" ? "Ann One" : "Bob Two", number: i + 1, teamRef: "t", teamName: "Team", color: "#ff8000" }));
const sim: Simulation = {
  run_id: "11111111-1111-1111-1111-111111111111", kind: "published", model_version: "1.2.0", n: 100, seed: 7, rain_probability: 0.1, safety_car_rate: 0.5, reproduced: true,
  drivers: ["ann", "bob"], samples: [],
  checkpoints: [{ n: 10, finishes: [[8, 1], [1, 8]], retirements: [1, 1] }, { n: 100, finishes: [[60, 30], [30, 60]], retirements: [10, 10] }],
};
const setup = (over: Partial<Simulation> = {}, actual: number | null = null) =>
  render(<SimulationPanel apiBaseUrl="http://api.test" published={{ ...sim, ...over }} cars={cars} selected="ann" onSelect={() => undefined} actual={actual} />);

afterEach(() => void (vi.unstubAllGlobals(), forgetAnswers()));

describe("SimulationPanel", () => {
  it("says the published run was reproduced and shows its final numbers", () => {
    setup({}, 2);
    expect(screen.getByText(/They give exactly the published chances/)).toBeInTheDocument();
    expect(screen.getByText(/Most often P1 \(60.0% of races\), out in 10.0%.*Really finished P2/)).toBeInTheDocument();
  });
  it("warns when it wasn't", () => {
    setup({ reproduced: false });
    expect(screen.getByText(/no longer give the published chances/)).toBeInTheDocument();
  });
  it("counts back to any earlier point", () => {
    setup();
    fireEvent.change(screen.getByRole("slider", { name: "Races counted" }), { target: { value: "0" } });
    expect(screen.getByText(/Most often P1 \(80.0% of races\)/)).toBeInTheDocument();
    expect(screen.getByText("10 races")).toBeInTheDocument();
  });
  it("labels a reader's own run as a what-if beside the published number", async () => {
    const own: Simulation = { ...sim, kind: "scenario", n: 500, seed: 1, reproduced: null, checkpoints: [{ n: 500, finishes: [[100, 300], [300, 100]], retirements: [100, 100] }] };
    const fetch = vi.fn<(request: Request) => Promise<Response>>(async () => new Response(JSON.stringify(own), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetch);
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Simulate 1,000 races" }));
    expect(await screen.findByText(/This is a what-if, not the published prediction/)).toBeInTheDocument();
    expect(screen.getByText(/Ann One wins 20.0% of these races, against 60.0% in the published prediction/)).toBeInTheDocument();
    expect(new URL(fetch.mock.calls[0]![0].url).searchParams.get("rain")).toBe("0.1");
  });
  it("explains a rate limit", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 429, headers: { "Content-Type": "application/problem+json" } })));
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Simulate 1,000 races" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/lot of simulations/));
  });
});

const w = (win_prob: number, expected_position: number) => ({ win_prob, expected_position });
const explanation: Explanation = {
  run_id: "r", model_version: "1.2.0", n: 10_000, rain_probability: 0, overtaking_difficulty: 0.5,
  drivers: [{ driver_ref: "ann", team: 1.2, driver: -0.4, grid: 0.05, pace: 0.85, spread: 0.5, base: w(0.3, 4), average_team: w(0.1, 7.5), average_driver: w(0.35, 3.5), no_grid: w(0.3, 4), races_seen: 1 }],
};

describe("WhyPanel", () => {
  it("only mentions parts large enough to matter", () => {
    expect(summary(explanation.drivers[0]!, "Ann")).toBe("For Ann, the car helps (+1.20) and the driver costs (−0.40). That adds up to +0.85 against an average car.");
    expect(summary({ ...explanation.drivers[0]!, team: 0, driver: 0.1, grid: 0 }, "Ann")).toMatch(/Nothing sets Ann apart/);
  });
  it("shows each swap against the prediction", () => {
    render(<WhyPanel explanation={explanation} cars={cars} selected="ann" />);
    expect(screen.getByRole("row", { name: /With an average car 10.0% P7.5 3.5 places worse/ })).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /no advantage to anyone 30.0% P4.0 no change/ })).toBeInTheDocument();
  });
});
