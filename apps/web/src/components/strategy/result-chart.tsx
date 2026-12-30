import type { components } from "@f1/contract";

type Comparison = components["schemas"]["ComparisonOut"];
type Verdict = components["schemas"]["SimulationOut"]["verdict"];

const list = (names: string[]) => (names.length < 2 ? (names[0] ?? "") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);

/** The answer in a few words. A gap smaller than the simulation can resolve is a tie, never a win. */
export function verdictText(verdict: Verdict, comparisons: Comparison[]): { title: string; detail: string } {
  const name = (c: Comparison) => (comparisons.some((o) => o !== c && o.name === c.name) ? `${c.name} (Strategy ${c.index + 1})` : c.name);
  const best = comparisons[0];
  if (verdict === "insufficient_data" || !best) {
    return comparisons.length < 2
      ? { title: "Nothing to compare yet", detail: "Add a second strategy to see which is quicker." }
      : { title: "Not enough simulated races to say", detail: "Raise the number of races and run it again." };
  }
  if (verdict === "equivalent") {
    const level = comparisons.filter((c) => c.equivalent_to_best);
    return { title: `${list(level.map(name))} are equivalent`, detail: "The difference between them is smaller than this simulation can tell apart." };
  }
  const next = comparisons[1]!;
  return { title: `${name(best)} is faster`, detail: `By ${next.delta_to_best_s.toFixed(1)} s on average over ${name(next)}.` };
}

/** 5402.13 -> "1:30:02.1" */
export function formatRaceTime(s: number): string {
  const tenths = Math.round(s * 10);
  const h = Math.floor(tenths / 36000);
  const m = Math.floor((tenths % 36000) / 600);
  const sec = (tenths % 600) / 10;
  return `${h}:${String(m).padStart(2, "0")}:${sec.toFixed(1).padStart(4, "0")}`;
}

/** Mean race time per strategy (fastest first) with p10 to p90 whiskers; the axis is zoomed to the spread so gaps are visible. */
export function ResultChart({ comparisons, verdict }: { comparisons: Comparison[]; verdict: Verdict }) {
  const answer = verdictText(verdict, comparisons);
  const tied = comparisons.filter((c) => c.equivalent_to_best).length > 1;
  const alone = comparisons.length < 2;
  const lo = Math.min(...comparisons.map((c) => c.p10_s));
  const hi = Math.max(...comparisons.map((c) => c.p90_s));
  const pad = Math.max((hi - lo) * 0.15, 1);
  const min = lo - pad;
  const pct = (v: number) => `${((v - min) / (hi + pad - min)) * 100}%`;
  return (
    <figure aria-label="Simulated race time by strategy" className="space-y-3">
      <div>
        <p className="condensed text-[26px] font-bold">{answer.title}</p>
        <p className="text-[17px] text-carbon-200">{answer.detail}</p>
      </div>
      <figcaption className="condensed text-xl font-bold">Race time (mean, p10 to p90)</figcaption>
      <ol className="space-y-4">
        {comparisons.map((c) => {
          const label = `${c.name} (Strategy ${c.index + 1})`;
          const best = c.equivalent_to_best;
          return (
            <li key={c.index} aria-label={label} className="space-y-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-[15px]">
                <span>
                  <span className="font-bold">{c.name}</span> <span className="text-carbon-500">Strategy {c.index + 1}</span>
                </span>
                <span className="condensed text-lg text-carbon-200">
                  {formatRaceTime(c.mean_time_s)}{alone ? "" : `, ${best ? (tied ? "level" : "best") : `+${c.delta_to_best_s.toFixed(1)} s`}`}
                </span>
              </div>
              <div className="relative h-4 rounded bg-carbon-950" aria-hidden>
                <div className={`absolute inset-y-0 left-0 rounded ${best ? "bg-team" : "bg-carbon-500"}`} style={{ width: pct(c.mean_time_s) }} />
                <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-white" style={{ left: pct(c.p10_s), width: `calc(${pct(c.p90_s)} - ${pct(c.p10_s)})` }} />
                <div className="absolute inset-y-0.5 w-0.5 bg-white" style={{ left: pct(c.p10_s) }} />
                <div className="absolute inset-y-0.5 w-0.5 bg-white" style={{ left: pct(c.p90_s) }} />
              </div>
              <p className="text-sm text-carbon-500">
                {alone ? null : <><span>{`Fastest in ${Math.round(c.win_prob_vs_best * 100)}% of simulations`}</span>. </>}p10 {formatRaceTime(c.p10_s)} to p90 {formatRaceTime(c.p90_s)}
              </p>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}
