"use client";

import { browserApi } from "@/lib/browser-api";
import { type components } from "@f1/contract";
import { cn } from "@f1/ui";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { gridDriver } from "@/lib/grid";
import { predictedOrder, type Simulation } from "@/lib/prediction-order";
import { GridView } from "./grid-view";
import { SimulationPanel } from "./simulation-panel";
import { WhyPanel, type Explanation } from "./why-panel";

type Run = components["schemas"]["PredictionRunOut"];
type Result = components["schemas"]["ResultRow"];

/** Everything about a run beyond its table. Each part is fetched on its own and simply left out if it can't be had. */
export function PredictionDetail({ apiBaseUrl, run, colors, table }: { apiBaseUrl: string; run: Run; colors: Record<string, string>; table: ReactNode }) {
  const [view, setView] = useState<"table" | "grid">("table");
  const [simulation, setSimulation] = useState<Simulation | null>(null);
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [older, setOlder] = useState(false);
  const [results, setResults] = useState<Result[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});
  useEffect(() => {
    const api = browserApi(apiBaseUrl);
    let live = true;
    const params = { path: { run_id: run.id } };
    void api.GET("/v1/predictions/runs/{run_id}/simulation", { params }).then(({ data, response }) => {
      if (!live) return;
      setSimulation(data ?? null);
      setOlder(response.status === 409);
    }, () => undefined);
    void api.GET("/v1/predictions/runs/{run_id}/explanation", { params }).then(({ data }) => live && setExplanation(data ?? null), () => undefined);
    void api.GET("/v1/races/{season}/{round}", { params: { path: { season: run.season, round: run.round } } }).then(({ data }) => {
      if (!live || !data) return;
      setResults(data.results.R ?? []);
      setNames(Object.fromEntries(Object.values(data.results).flat().map((r) => [r.team.ref, r.team.name])));
    }, () => undefined);
    return () => {
      live = false;
    };
  }, [apiBaseUrl, run]);

  const cars = useMemo(
    () => {
      const order = predictedOrder(run.drivers);
      return [...run.drivers]
        .sort((a, b) => (order.get(a.driver.ref)?.slot ?? 0) - (order.get(b.driver.ref)?.slot ?? 0))
        .map((d) => gridDriver({ driver: d.driver, team: { id: d.team_ref, ref: d.team_ref, name: names[d.team_ref] ?? d.team_ref.replaceAll("_", " ") } }, colors, run.season));
    },
    [run, colors, names],
  );
  const [selected, setSelected] = useState(() => cars[0]?.ref ?? "");
  const actual = results.find((r) => r.driver.ref === selected)?.position ?? null;
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div role="group" aria-label="View" className="inline-flex rounded-lg bg-carbon-800 p-1">
          {(["table", "grid"] as const).map((v) => (
            <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={cn("min-h-11 rounded-md px-4 font-semibold", view === v ? "bg-carbon-50 text-carbon-950" : "text-carbon-200 hover:text-white")}>
              {v === "table" ? "Table" : "3D grid"}
            </button>
          ))}
        </div>
        {view === "table" ? table : <GridView run={run} cars={cars} results={results} simulation={simulation} selected={selected} onSelect={setSelected} />}
      </div>
      {simulation ? <SimulationPanel apiBaseUrl={apiBaseUrl} published={simulation} cars={cars} selected={selected} onSelect={setSelected} actual={actual} /> : null}
      {explanation ? <WhyPanel explanation={explanation} cars={cars} selected={selected} /> : null}
      {older ? <p className="text-[15px] text-carbon-200">This prediction was made by an earlier model, so its simulation can&apos;t be played back.</p> : null}
    </div>
  );
}
