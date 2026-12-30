/**
 * The strategy model of f1_core.strategy, run in the browser when the service can't be reached.
 * All its constants come from public/saved/strategy-model.json, which is exported from f1_core, and
 * strategy-model.test.ts checks the lap times against the Python ones. The simulated races use a different
 * random generator, so simulated results agree within the simulation's own error, not to the last digit.
 */
import type { components } from "@f1/contract";
import type { Compound } from "./strategy-form";

type TimelineIn = components["schemas"]["TimelineIn"];
type Timelines = components["schemas"]["TimelinesOut"];
type SimulateIn = components["schemas"]["SimulateIn"];
export type Tyre = components["schemas"]["TyreOut"];
export type LocalSimulation = Pick<components["schemas"]["SimulationOut"], "verdict" | "comparisons">;

export interface StrategyModel {
  base_lap_s: number;
  vsc_probability: number;
  lap_noise_s: number;
  pit_time_sigma_s: number;
  cliff_s_per_lap: number;
  wrong_tyre_penalty_s: number;
  sc_laps: number;
  vsc_laps: number;
  sc_pit_saving: number;
  vsc_pit_saving: number;
  tie_s: number;
  equivalent_s: number;
  sigmas: number;
  min_races: number;
  neutral: Tyre[];
  circuits: Record<string, Tyre[]>;
}

const DRY = new Set<Compound>(["SOFT", "MEDIUM", "HARD"]);

/** Python's round(): halves go to the even neighbour. */
function pyRound(x: number): number {
  const down = Math.floor(x);
  const rest = x - down;
  return rest > 0.5 || (rest === 0.5 && down % 2 !== 0) ? down + 1 : down;
}

export function tyresFor(model: StrategyModel, circuitRef: string | null, wear: number): Tyre[] {
  const tyres = (circuitRef ? model.circuits[circuitRef] : undefined) ?? model.neutral;
  if (wear === 1) return tyres;
  return tyres.map((t) => ({ ...t, deg_per_lap_s: t.deg_per_lap_s * wear, cliff_lap: t.cliff_lap === null ? null : Math.max(1, pyRound(t.cliff_lap / wear)) }));
}

type Inputs = Pick<TimelineIn, "total_laps" | "wet" | "fuel_effect_s" | "strategies">;

/** Each lap without luck or pit stops, the tyre age at its start, and the laps that end in the pits. */
function plan(model: StrategyModel, tyres: Tyre[], inputs: Inputs, stints: Inputs["strategies"][number]["stints"]) {
  const times: number[] = [];
  const ages: number[] = [];
  const stops: number[] = [];
  for (const stint of stints) {
    const tyre = tyres.find((t) => t.compound === stint.compound)!;
    for (let age = 0; age < stint.laps; age++) {
      const left = inputs.total_laps - times.length - 1;
      let t = model.base_lap_s + tyre.base_delta_s + tyre.deg_per_lap_s * age;
      if (tyre.cliff_lap !== null && age > tyre.cliff_lap) t += model.cliff_s_per_lap * (age - tyre.cliff_lap);
      if ((inputs.wet ?? false) === DRY.has(stint.compound)) t += model.wrong_tyre_penalty_s;
      times.push(t + (inputs.fuel_effect_s ?? 0.03) * left);
      ages.push(age);
    }
    stops.push(times.length);
  }
  stops.pop(); // the last stint ends at the flag
  return { times, ages, stops };
}

export function localTimeline(model: StrategyModel, circuitRef: string | null, request: TimelineIn): Timelines {
  const tyres = tyresFor(model, circuitRef, request.tyre_wear ?? 1);
  const sc = request.safety_car_lap ?? null;
  return {
    tyres,
    strategies: request.strategies.map((s) => {
      const { times, ages, stops } = plan(model, tyres, request, s.stints);
      const loss = stops.map((lap) => {
        const under = sc !== null && sc <= lap && lap < sc + model.sc_laps;
        return { lap, loss_s: request.pit_loss_s * (under ? 1 - model.sc_pit_saving : 1), under_safety_car: under };
      });
      let total = 0;
      const cumulative = times.map((t, i) => (total += t + (loss.find((x) => x.lap === i + 1)?.loss_s ?? 0)));
      return { name: s.name, lap_time_s: times, cumulative_s: cumulative, tyre_age: ages, stops: loss };
    }),
  };
}

/** mulberry32: small, fast, and the same everywhere for a given seed. */
function generator(seed: number) {
  let a = seed >>> 0;
  const uniform = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32;
  };
  const normal = () => Math.sqrt(-2 * Math.log(1 - uniform())) * Math.cos(2 * Math.PI * uniform());
  return { uniform, normal };
}

/** Linear interpolation between ranks, as numpy does it. */
function percentile(sorted: Float64Array, p: number): number {
  const at = (sorted.length - 1) * p;
  const low = sorted[Math.floor(at)]!;
  return low + (sorted[Math.ceil(at)]! - low) * (at - Math.floor(at));
}

export function localSimulation(model: StrategyModel, circuitRef: string | null, request: SimulateIn): LocalSimulation {
  const n = request.n ?? 5000;
  const laps = request.total_laps;
  const tyres = tyresFor(model, circuitRef, request.tyre_wear ?? 1);
  const plans = request.strategies.map((s) => {
    const { times, stops } = plan(model, tyres, request, s.stints);
    return { base: times.reduce((a, b) => a + b, 0), stops };
  });
  const { uniform, normal } = generator(request.seed ?? 0);
  const totals = plans.map(() => new Float64Array(n));
  const wins = plans.map(() => 0);
  const most = Math.max(...plans.map((p) => p.stops.length));
  for (let race = 0; race < n; race++) {
    // Every strategy runs the same races: one draw of luck, shared.
    const sc = uniform() < request.safety_car_probability;
    const scStart = 1 + Math.floor(uniform() * laps);
    const vsc = uniform() < model.vsc_probability;
    const vscStart = 1 + Math.floor(uniform() * laps);
    const noise = normal() * model.lap_noise_s * Math.sqrt(laps); // the sum of a race of independent laps
    const pit = Array.from({ length: most }, () => request.pit_loss_s + normal() * model.pit_time_sigma_s);
    let best = Infinity;
    plans.forEach((p, i) => {
      let t = p.base + noise;
      p.stops.forEach((lap, k) => {
        const underSc = sc && lap >= scStart && lap < scStart + model.sc_laps;
        const underVsc = vsc && lap >= vscStart && lap < vscStart + model.vsc_laps;
        t += pit[k]! * (underSc ? 1 - model.sc_pit_saving : underVsc ? 1 - model.vsc_pit_saving : 1);
      });
      totals[i]![race] = t;
      best = Math.min(best, t);
    });
    const level = totals.flatMap((t, i) => (t[race]! <= best + model.tie_s ? [i] : []));
    for (const i of level) wins[i]! += 1 / level.length;
  }
  const means = totals.map((t) => t.reduce((a, b) => a + b, 0) / n);
  const quickest = means.indexOf(Math.min(...means));
  const reference = totals[quickest]!;
  const comparisons = totals
    .map((t, i) => {
      const gap = means[i]! - means[quickest]!;
      const spread = Math.sqrt(t.reduce((sum, x, race) => sum + (x - reference[race]! - gap) ** 2, 0) / n);
      const sorted = Float64Array.from(t).sort();
      return {
        index: i, name: request.strategies[i]!.name, mean_time_s: means[i]!, p10_s: percentile(sorted, 0.1), p90_s: percentile(sorted, 0.9),
        win_prob_vs_best: wins[i]! / n, delta_to_best_s: gap,
        equivalent_to_best: gap <= Math.max(model.equivalent_s, (model.sigmas * spread) / Math.sqrt(n)),
      };
    })
    .sort((a, b) => a.mean_time_s - b.mean_time_s || a.index - b.index);
  const verdict = comparisons.length < 2 || n < model.min_races ? "insufficient_data" : comparisons[1]!.equivalent_to_best ? "equivalent" : "faster";
  return { verdict, comparisons };
}

let loading: Promise<StrategyModel | null> | null = null;

/** The model's numbers, fetched once and only when they are needed. */
export function loadStrategyModel(): Promise<StrategyModel | null> {
  loading ??= fetch("/saved/strategy-model.json")
    .then((r) => (r.ok ? (r.json() as Promise<StrategyModel>) : null))
    .catch(() => null)
    .then((m) => {
      if (!m) loading = null; // try again next time
      return m;
    });
  return loading;
}
