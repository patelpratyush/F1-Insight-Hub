import type { components } from "@f1/contract";

type Comparison = components["schemas"]["ComparisonOut"];

/** 5402.13 -> "1:30:02.1" */
export function formatRaceTime(s: number): string {
  const tenths = Math.round(s * 10);
  const h = Math.floor(tenths / 36000);
  const m = Math.floor((tenths % 36000) / 600);
  const sec = (tenths % 600) / 10;
  return `${h}:${String(m).padStart(2, "0")}:${sec.toFixed(1).padStart(4, "0")}`;
}

/** Mean race time per strategy (fastest first) with p10 to p90 whiskers; the axis is zoomed to the spread so gaps are visible. */
export function ResultChart({ comparisons }: { comparisons: Comparison[] }) {
  const lo = Math.min(...comparisons.map((c) => c.p10_s));
  const hi = Math.max(...comparisons.map((c) => c.p90_s));
  const pad = Math.max((hi - lo) * 0.15, 1);
  const min = lo - pad;
  const pct = (v: number) => `${((v - min) / (hi + pad - min)) * 100}%`;
  return (
    <figure aria-label="Simulated race time by strategy" className="space-y-3">
      <figcaption className="text-sm uppercase tracking-widest text-carbon-500">Race time (mean, p10 to p90)</figcaption>
      <ol className="space-y-4">
        {comparisons.map((c, i) => {
          const label = `${c.name} (Strategy ${c.index + 1})`;
          const best = i === 0; // sorted fastest first
          return (
            <li key={c.index} aria-label={label} className="space-y-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
                <span>
                  <span className="font-bold">{c.name}</span> <span className="text-carbon-500">Strategy {c.index + 1}</span>
                </span>
                <span className="tabular text-carbon-200">
                  {formatRaceTime(c.mean_time_s)} · {best ? "Best" : `+${c.delta_to_best_s.toFixed(1)} s`}
                </span>
              </div>
              <div className="relative h-4 rounded bg-carbon-800" aria-hidden>
                <div className={`absolute inset-y-0 left-0 rounded ${best ? "bg-team" : "bg-carbon-500"}`} style={{ width: pct(c.mean_time_s) }} />
                <div className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-white" style={{ left: pct(c.p10_s), width: `calc(${pct(c.p90_s)} - ${pct(c.p10_s)})` }} />
                <div className="absolute inset-y-0.5 w-0.5 bg-white" style={{ left: pct(c.p10_s) }} />
                <div className="absolute inset-y-0.5 w-0.5 bg-white" style={{ left: pct(c.p90_s) }} />
              </div>
              <p className="text-xs text-carbon-500">
                <span>{`Fastest in ${Math.round(c.win_prob_vs_best * 100)}% of simulations`}</span> · p10 {formatRaceTime(c.p10_s)} to p90 {formatRaceTime(c.p90_s)}
              </p>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}
