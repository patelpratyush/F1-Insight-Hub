import type { components } from "@f1/contract";
import type { Placing } from "@/three/field/formation";

type Row = components["schemas"]["DriverPredictionOut"];
type Result = components["schemas"]["ResultRow"];
export type Simulation = components["schemas"]["PredictionSimulationOut"];

export interface OrderedCar extends Placing {
  /** Places gained (positive) or lost against the starting grid. */
  change: number | null;
}
export type Order = Map<string, OrderedCar>;

const withChanges = (refs: readonly string[], grid: Map<string, number>, outs: ReadonlySet<string>): Order =>
  new Map(refs.map((ref, slot) => [ref, { slot, out: outs.has(ref), change: outs.has(ref) ? null : (grid.get(ref) ?? slot) - slot }]));

/** Slot of every car on the grid the simulation used, 0 for pole. */
const startSlots = (rows: readonly Row[]) => new Map([...rows].sort((a, b) => a.grid - b.grid).map((r, i) => [r.driver.ref, i]));

export const startingOrder = (rows: readonly Row[]): Order =>
  new Map([...startSlots(rows)].map(([ref, slot]) => [ref, { slot, out: false, change: null }]));

/**
 * The predicted order: by average simulated finish, the same ranking the table opens with. The car most
 * likely to win can stand behind the car with the better average, because a favourite that retires
 * often has a worse average.
 */
export function predictedOrder(rows: readonly Row[]): Order {
  const refs = [...rows].sort((a, b) => a.expected_position - b.expected_position || b.win_prob - a.win_prob).map((r) => r.driver.ref);
  return withChanges(refs, startSlots(rows), new Set());
}

/** The classified result, unclassified cars at the back. Drivers the prediction didn't include are left out. */
export function actualOrder(rows: readonly Row[], results: readonly Result[]): Order | null {
  const known = new Set(rows.map((r) => r.driver.ref));
  const raced = results.filter((r) => known.has(r.driver.ref));
  if (raced.length === 0) return null;
  const sorted = [...raced].sort((a, b) => (a.position ?? 999) - (b.position ?? 999));
  const outs = new Set(sorted.filter((r) => r.position === null).map((r) => r.driver.ref));
  // In the prediction but never started: off the back with the retirements.
  const missing = rows.map((r) => r.driver.ref).filter((ref) => !raced.some((r) => r.driver.ref === ref));
  for (const ref of missing) outs.add(ref);
  return withChanges([...sorted.map((r) => r.driver.ref), ...missing], startSlots(rows), outs);
}

/** One race out of the simulation, exactly as the model drew it. */
export function sampleOrder(rows: readonly Row[], sim: Simulation, race: number): Order | null {
  const sample = sim.samples[race];
  if (!sample) return null;
  const refs = sample.order.map((i) => sim.drivers[i]!);
  return withChanges(refs, startSlots(rows), new Set(sample.retired.map((i) => sim.drivers[i]!)));
}

export interface Tally {
  n: number;
  /** Share of races finished in each position, first to last. */
  finishes: number[];
  retired: number;
  win: number;
}

/** One driver's results after the first `n` races of a simulation. */
export function tally(sim: Simulation, ref: string, checkpoint: number): Tally | null {
  const driver = sim.drivers.indexOf(ref);
  const c = sim.checkpoints[checkpoint];
  const counts = c?.finishes[driver];
  if (!c || !counts) return null;
  return { n: c.n, finishes: counts.map((k) => k / c.n), retired: (c.retirements[driver] ?? 0) / c.n, win: (counts[0] ?? 0) / c.n };
}

/** Half-width of the 95% interval that comes only from having run a limited number of races. */
export const samplingError = (p: number, n: number): number => 1.96 * Math.sqrt(Math.max(p * (1 - p), 0) / Math.max(1, n));
