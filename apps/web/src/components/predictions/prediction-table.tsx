"use client";
import { browserApi } from "@/lib/browser-api";
import { useApiReturned } from "@/lib/saved-state";
import { isOutage, NOT_SAVED } from "@/lib/saved-data";
import { type components } from "@f1/contract";
import Link from "@/components/link";
import { teamStyle } from "@/components/team-theme";
import { useEffect, useMemo, useState } from "react";
import { NEUTRAL } from "@/lib/home";
import { LocalTime } from "@/components/local-time";
import { GridSourceBadge } from "./grid-source-badge";
import { PredictionDetail } from "./prediction-detail";
import { PositionRange } from "./position-range";
import { ProbabilityBar } from "./probability-bars";

type Run = components["schemas"]["PredictionRunOut"];
type RunSummary = components["schemas"]["PredictionRunSummary"];
type Row = components["schemas"]["DriverPredictionOut"];
type SortKey = "grid" | "win_prob" | "podium_prob" | "points_prob" | "expected_position" | "dnf_prob";

const COLUMNS: { key: SortKey; label: string; hint: string; firstDir: "ascending" | "descending" }[] = [
  { key: "grid", label: "Grid", hint: "Starting slot used by the simulation (1 = pole).", firstDir: "ascending" },
  { key: "win_prob", label: "Win %", hint: "Share of simulated races this driver won.", firstDir: "descending" },
  { key: "podium_prob", label: "Podium %", hint: "Share of simulated races finishing in the top 3.", firstDir: "descending" },
  { key: "points_prob", label: "Points %", hint: "Share of simulated races finishing in the top 10.", firstDir: "descending" },
  {
    key: "expected_position", label: "Expected position", firstDir: "ascending",
    hint: "Average finishing position across simulations. The bar spans the middle 95% of outcomes: a wide bar means the model is unsure.",
  },
  { key: "dnf_prob", label: "DNF %", hint: "Share of simulated races where the driver did not finish.", firstDir: "descending" },
];

/** Timing-tower style table; sorting is client-side since a grid is at most ~22 rows. */
export function PredictionTable({ drivers, colors }: { drivers: Row[]; colors: Record<string, string> }) {
  const [sort, setSort] = useState<{ key: SortKey; dir: "ascending" | "descending" }>({ key: "expected_position", dir: "ascending" });
  const rows = useMemo(() => {
    const sign = sort.dir === "ascending" ? 1 : -1;
    return [...drivers].sort((a, b) => sign * (a[sort.key] - b[sort.key]) || a.expected_position - b.expected_position);
  }, [drivers, sort]);
  const toggle = (key: SortKey, firstDir: "ascending" | "descending") =>
    setSort((s) => (s.key === key ? { key, dir: s.dir === "ascending" ? "descending" : "ascending" } : { key, dir: firstDir }));

  return (
    <div className="overflow-x-auto rounded-[14px] bg-carbon-800 px-2 py-3 md:px-4">
      <table className="w-full text-left tabular-nums">
        <caption className="sr-only">Race prediction per driver. Column headers sort the table.</caption>
        <thead className="text-sm text-carbon-500">
          <tr>
            <th scope="col" className="w-10 pr-3 text-right font-normal">#</th>
            <th scope="col" className="pl-1 font-normal">Driver</th>
            {COLUMNS.map((c) => (
              <th key={c.key} scope="col" aria-sort={sort.key === c.key ? sort.dir : "none"} className="px-2 text-right font-normal">
                <button type="button" title={c.hint} onClick={() => toggle(c.key, c.firstDir)} className="inline-flex min-h-11 items-center gap-1 whitespace-nowrap hover:text-white">
                  {c.label}
                  <span aria-hidden>{sort.key === c.key ? (sort.dir === "ascending" ? "▲" : "▼") : ""}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.driver.id} className="border-t border-carbon-950/60" style={teamStyle(colors[r.team_ref] ?? NEUTRAL)}>
              <td className="condensed py-2 pr-3 text-right text-[22px] font-bold text-carbon-500">{i + 1}</td>
              <td className="py-2 pl-1">
                <span className="flex items-center gap-3">
                  <span aria-hidden className="h-7 w-1.5 shrink-0 rounded-sm bg-team" />
                  <span className="condensed w-12 text-xl font-extrabold tracking-wide">{r.driver.code ?? r.driver.family_name.slice(0, 3).toUpperCase()}</span>
                  <Link href={`/drivers/${r.driver.ref}`} className="hidden min-h-11 items-center whitespace-nowrap text-[15px] text-carbon-200 hover:text-carbon-50 hover:underline sm:inline-flex">
                    {r.driver.given_name} {r.driver.family_name}
                  </Link>
                </span>
              </td>
              <td className="condensed px-2 text-right text-lg text-carbon-200">{r.grid}</td>
              <td className="px-2 text-right"><ProbabilityBar value={r.win_prob} /></td>
              <td className="px-2 text-right"><ProbabilityBar value={r.podium_prob} /></td>
              <td className="px-2 text-right"><ProbabilityBar value={r.points_prob} /></td>
              <td className="px-2"><span className="flex justify-end"><PositionRange expected={r.expected_position} ci={r.position_ci95} gridSize={drivers.length} /></span></td>
              <td className="px-2 text-right"><ProbabilityBar value={r.dnf_prob} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type Load = { kind: "loading" } | { kind: "none" } | { kind: "error"; message: string } | { kind: "ready"; run: Run };

/** Fetches in the browser, like the replay: the API's caching headers apply directly. */
export function PredictionView({ apiBaseUrl, season, round, raceStart = null }: { apiBaseUrl: string; season: number; round: number; raceStart?: string | null }) {
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [history, setHistory] = useState<RunSummary[]>([]);
  const [colors, setColors] = useState<Record<string, string>>({});
  const [returns, setReturns] = useState(0);
  useApiReturned(() => setReturns((n) => n + 1));

  useEffect(() => {
    const api = browserApi(apiBaseUrl);
    const path = { season, round };
    let cancelled = false;
    (async () => {
      try {
        const [res, hist] = await Promise.all([
          api.GET("/v1/predictions/{season}/{round}", { params: { path } }),
          api.GET("/v1/predictions/{season}/{round}/history", { params: { path } }).catch(() => null),
        ]);
        if (cancelled) return;
        if (res.response.status === 404) return setLoad({ kind: "none" });
        if (!res.data) {
          const detail: unknown = res.error?.detail; // a string for problems, a list for 422 validation errors
          return setLoad({ kind: "error", message: isOutage(res.response) ? NOT_SAVED : typeof detail === "string" ? detail : "The service gave no reason." });
        }
        setLoad({ kind: "ready", run: res.data });
        setHistory(hist?.data ?? []);
        // Colours are decoration: a team that fails to load keeps the default accent.
        const refs = [...new Set(res.data.drivers.map((d) => d.team_ref))];
        const teams = await Promise.allSettled(refs.map((ref) => api.GET("/v1/teams/{ref}", { params: { path: { ref } } })));
        if (cancelled) return;
        setColors(Object.fromEntries(teams.flatMap((t, i) => (t.status === "fulfilled" && t.value.data ? [[refs[i]!, t.value.data.color]] : []))));
      } catch {
        if (!cancelled) setLoad({ kind: "error", message: NOT_SAVED });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, season, round, returns]);

  if (load.kind !== "ready") {
    const copy = {
      loading: ["Loading prediction", "Fetching the latest model run."],
      none: ["Predictions are published after qualifying", "No model run for this race yet. Check back once qualifying is done."],
      error: ["Couldn't load the prediction", load.kind === "error" ? load.message : ""],
    }[load.kind];
    return (
      <div role="status" className="rounded-[14px] bg-carbon-800 px-6 py-12 text-center">
        <p className="condensed text-[26px] font-bold">{copy[0]}</p>
        <p className="mt-2 text-carbon-200">{copy[1]}</p>
      </div>
    );
  }

  const { run } = load;
  const earlier = history.filter((h) => h.id !== run.id);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 text-[15px] text-carbon-200">
        <GridSourceBadge source={run.grid_source} />
        <span>
          <Link href="/methodology" className="underline underline-offset-4 hover:text-white">Model v{run.model_version.replace(/^v/, "")}</Link>, ran <LocalTime iso={run.created_at} />
        </span>
      </div>
      {raceStart && new Date(run.created_at) > new Date(raceStart) ? (
        <p className="max-w-3xl text-[15px] leading-relaxed text-carbon-200">
          Worked out after the race. The model was given only the grid and results from earlier races, not how this one ended.
        </p>
      ) : null}
      <PredictionDetail key={run.id} apiBaseUrl={apiBaseUrl} run={run} colors={colors} table={<PredictionTable drivers={run.drivers} colors={colors} />} />
      <p className="max-w-3xl text-[15px] leading-relaxed text-carbon-200">
        These are probabilities from thousands of simulated races, not a forecast of one result. The bar under Expected position spans
        the middle 95% of simulated finishes; a wide bar means the model is unsure. Hover a column header for what it measures.
      </p>
      {earlier.length > 0 ? (
        <details className="text-[15px] text-carbon-200">
          <summary className="flex min-h-11 cursor-pointer items-center">Earlier runs ({earlier.length})</summary>
          <ul className="mt-2 space-y-1">
            {earlier.map((h) => (
              <li key={h.id} className="tabular-nums">
                <LocalTime iso={h.created_at} />, model v{h.model_version.replace(/^v/, "")}, {h.grid_source} grid
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}
