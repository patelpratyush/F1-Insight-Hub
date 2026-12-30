import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StrategyBuilder } from "./strategy-builder";

const RESULT = {
  id: "00000000-0000-0000-0000-000000000001",
  params_hash: "abc",
  cached: false,
  comparisons: [
    { index: 1, name: "Two-stop", mean_time_s: 5400.5, p10_s: 5395, p90_s: 5406, win_prob_vs_best: 0.62, delta_to_best_s: 0 },
    { index: 0, name: "One-stop", mean_time_s: 5402.1, p10_s: 5397, p90_s: 5408, win_prob_vs_best: 0.38, delta_to_best_s: 1.6 },
  ],
  explanation: { headline: "Strategy 2 is quicker", reasons: ["Fresher tyres"], risks: ["Traffic"], recommendation: "Run Strategy 2" },
  explanation_source: "ai",
};

const json = (status: number, body: unknown) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function stubFetch(impl: () => Promise<Response>) {
  const fetch = vi.fn(impl);
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

describe("StrategyBuilder", () => {
  it("arrow keys move a pit stop one lap and can never empty a stint", () => {
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    const stop = screen.getAllByRole("slider", { name: "Strategy 1 pit stop 1" })[0]!;
    const start = Number(stop.getAttribute("aria-valuenow"));
    fireEvent.keyDown(stop, { key: "ArrowRight" });
    expect(stop).toHaveAttribute("aria-valuenow", String(start + 1));
    for (let i = 0; i < 100; i++) fireEvent.keyDown(stop, { key: "ArrowLeft" });
    expect(stop).toHaveAttribute("aria-valuenow", "1"); // stint 1 keeps one lap
    for (let i = 0; i < 100; i++) fireEvent.keyDown(stop, { key: "ArrowRight" });
    expect(stop).toHaveAttribute("aria-valuenow", stop.getAttribute("aria-valuemax"));
    expect(Number(stop.getAttribute("aria-valuemax"))).toBe(56); // 57-lap race: last stint keeps one lap
  });

  it("shows a loading state, then results with the AI label and Strategy N tags", async () => {
    let resolve: (r: Response) => void = () => {};
    stubFetch(() => new Promise<Response>((r) => (resolve = r)));
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByText("Simulating…")).toBeInTheDocument();
    resolve(await json(200, RESULT));
    expect(await screen.findByText("AI-generated")).toBeInTheDocument();
    expect(screen.getByText("Fastest in 62% of simulations")).toBeInTheDocument();
    expect(screen.getByText("Strategy 2 is quicker")).toBeInTheDocument();
    expect(screen.getByRole("listitem", { name: /Two-stop \(Strategy 2\)/ })).toBeInTheDocument();
  });

  it("calls nothing the best when there is only one strategy", async () => {
    const only = { ...RESULT.comparisons[0], win_prob_vs_best: 1, equivalent_to_best: true };
    stubFetch(() => json(200, { ...RESULT, verdict: "insufficient_data", comparisons: [only] }));
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByText("Nothing to compare yet")).toBeInTheDocument();
    expect(screen.queryByText(/Fastest in|, best/)).not.toBeInTheDocument();
  });

  it("labels a deterministic explanation as an auto-generated summary", async () => {
    stubFetch(() => json(200, { ...RESULT, explanation_source: "fallback" }));
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByText("Auto-generated summary")).toBeInTheDocument();
    expect(screen.queryByText("AI-generated")).not.toBeInTheDocument();
  });

  it("shows the rate-limit message on 429", async () => {
    stubFetch(() => json(429, { type: "about:blank", title: "Too Many Requests", status: 429 }));
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Too many simulations/);
  });

  it("shows the server's 422 code and message on the strategy it names", async () => {
    stubFetch(() =>
      json(422, { title: "Invalid strategy", status: 422, code: "LAP_COUNT_MISMATCH", message: "Stints cover 50 laps but the race is 57 laps.", strategy: 0 }),
    );
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    const alerts = await screen.findAllByRole("alert");
    expect(alerts.some((a) => a.textContent?.includes("LAP_COUNT_MISMATCH"))).toBe(true);
  });

  it("blocks an invalid form without calling the api", () => {
    const fetch = stubFetch(() => json(200, RESULT));
    render(<StrategyBuilder apiBaseUrl="http://api.test" />);
    fireEvent.change(screen.getAllByLabelText("Stint 2 compound")[0]!, { target: { value: "MEDIUM" } });
    expect(screen.getByRole("alert")).toHaveTextContent("A dry race must use at least two different dry compounds.");
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));
    expect(fetch).not.toHaveBeenCalled();
  });

  describe("choosing a circuit", () => {
    const races = [{ season: 2026, round: 1, name: "Australian Grand Prix" }, { season: 2026, round: 6, name: "Monaco Grand Prix" }];
    const track = (laps: number) => ({ laps, deg_severity: 0.5 });
    const driver = { id: "n", ref: "norris", code: "NOR", given_name: "Lando", family_name: "Norris", number: 4 };
    const history = { total_laps: 58, drivers: [{ driver, pit_stops: [], stints: [{ n: 1, compound: "SOFT", laps: 20, lap_start: 1, lap_end: 20 }, { n: 2, compound: "HARD", laps: 38, lap_start: 21, lap_end: 58 }] }] };
    /** Answers wait until they are let go, by path. */
    const hold = () => {
      const waiting: Record<string, () => void> = {};
      vi.stubGlobal("fetch", vi.fn((r: Request) => new Promise<Response>((done) => {
        const path = new URL(r.url).pathname;
        const body = path.includes("/tracks/") ? track(path.endsWith("/1") ? 58 : 78) : path.endsWith("/1/strategy") ? history : { total_laps: null, drivers: [] };
        waiting[path] = () => void json(200, body).then(done);
      })));
      return (round: number) => {
        waiting[`/v1/strategy/tracks/2026/${round}`]!();
        waiting[`/v1/races/2026/${round}/strategy`]!();
      };
    };
    const pick = (round: number) => fireEvent.change(screen.getByRole("combobox", { name: "Circuit" }), { target: { value: String(round) } });
    const laps = () => screen.getByRole("spinbutton", { name: "Race laps" });

    it("keeps a strategy added while the circuit was loading, and offers what was really raced", async () => {
      const answer = hold();
      render(<StrategyBuilder apiBaseUrl="http://api.test" races={races} />);
      pick(1);
      fireEvent.click(screen.getByRole("button", { name: "Add strategy" }));
      answer(1);
      await vi.waitFor(() => expect(laps()).toHaveValue(58));
      expect(screen.getByLabelText("Strategy 2 name")).toBeInTheDocument();
      expect(screen.getByRole("option", { name: /Norris/ })).toBeInTheDocument();
    });

    it("ignores a late answer for a circuit that is no longer chosen", async () => {
      const answer = hold();
      render(<StrategyBuilder apiBaseUrl="http://api.test" races={races} />);
      pick(1);
      pick(6);
      answer(6);
      await vi.waitFor(() => expect(laps()).toHaveValue(78));
      answer(1);
      await new Promise((r) => setTimeout(r, 30));
      expect(laps()).toHaveValue(78);
    });
  });
});
