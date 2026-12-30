import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ResultChart, verdictText } from "./result-chart";

const row = (index: number, delta: number, level: boolean, name = `Plan ${"AB"[index]}`) => ({
  index, name, mean_time_s: 5400 + delta, p10_s: 5390 + delta, p90_s: 5410 + delta, win_prob_vs_best: 0.5, delta_to_best_s: delta, equivalent_to_best: level,
});

describe("verdictText", () => {
  it("names the faster strategy, whichever it is", () => {
    expect(verdictText("faster", [row(0, 0, true), row(1, 3.21, false)])).toEqual({ title: "Plan A is faster", detail: "By 3.2 s on average over Plan B." });
    expect(verdictText("faster", [row(1, 0, true), row(0, 3.21, false)]).title).toBe("Plan B is faster");
  });
  it("calls a tie a tie, and tells same-named plans apart", () => {
    expect(verdictText("equivalent", [row(0, 0, true, "One stop"), row(1, 0, true, "One stop")]).title).toBe("One stop (Strategy 1) and One stop (Strategy 2) are equivalent");
  });
  it("says what is missing when there is no comparison", () => {
    expect(verdictText("insufficient_data", [row(0, 0, true)]).title).toBe("Nothing to compare yet");
    expect(verdictText("insufficient_data", [row(0, 0, true), row(1, 1, false)]).title).toBe("Not enough simulated races to say");
  });
});

it("marks no row as best in a tie", () => {
  render(<ResultChart verdict="equivalent" comparisons={[row(0, 0, true), row(1, 0.02, true)]} />);
  expect(screen.getByText("Plan A and Plan B are equivalent")).toBeInTheDocument();
  expect(screen.queryByText(/best/)).toBeNull();
  expect(screen.getAllByText(/level/)).toHaveLength(2);
});
