import type { Metadata } from "next";
import type { ReactNode } from "react";
import { DataTable } from "@f1/ui";
import { SavedNotice } from "@/components/saved-notice";
import { getApi, PUBLIC, savedAt } from "@/lib/api";
import { keepLastGood } from "@/lib/last-good";

/** Said here too: a page built while the API is down makes no cached request to take it from, and would never refresh. */
export const revalidate = 60;

export const metadata: Metadata = { title: "Methodology" };

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-20 space-y-3 rounded-[14px] bg-carbon-800 p-6">
      <h2 className="condensed text-[26px] font-bold leading-tight">{title}</h2>
      <div className="space-y-3 text-[17px] leading-relaxed text-carbon-200">{children}</div>
    </section>
  );
}

async function Backtests() {
  // Prerendered at build time, when the API may be unreachable: show the unavailable state then.
  const { data, response } = await getApi()
    .GET("/v1/predictions/backtests", PUBLIC)
    .catch(() => ({ data: undefined, response: undefined }));
  keepLastGood(!response || response.status >= 500 || savedAt() !== null);
  if (!data) {
    return <p className="text-carbon-500">{response?.status === 404 ? "Backtest not published yet." : "Backtest metrics are unavailable right now."}</p>;
  }
  return (
    <>
      <SavedNotice />
      <p className="text-sm text-carbon-500">
        Model {data.model_version}, published {data.created_at.slice(0, 10)}. Lower Brier is better; rank correlation is the mean Spearman
        correlation of predicted and actual finishing order (1 is perfect).
      </p>
      <div className="overflow-x-auto">
        <DataTable aria-label="Backtest metrics by season" className="tabular">
          <thead>
            <tr>
              <th>Season</th>
              <th>Type</th>
              <th className="text-right">Races</th>
              <th className="text-right">Brier (win)</th>
              <th className="text-right">Brier (podium)</th>
              <th className="text-right">Rank correlation</th>
            </tr>
          </thead>
          <tbody>
            {data.seasons.map((s) => (
              <tr key={s.season} className="border-t border-carbon-950/60">
                <td>{s.season}</td>
                <td>{s.reset ? <span className="rounded bg-timing-purple px-2 py-0.5 text-xs font-bold text-white">Regulation reset</span> : "Normal"}</td>
                <td className="text-right">{s.n_races}</td>
                <td className="text-right">{s.brier_win.toFixed(4)}</td>
                <td className="text-right">{s.brier_podium.toFixed(4)}</td>
                <td className="text-right">{s.rank_corr.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
      </div>
    </>
  );
}

export default function MethodologyPage() {
  return (
    <section className="max-w-3xl space-y-6">
      <header className="space-y-3 pb-2">
        <h1 className="display text-5xl md:text-7xl">Methodology</h1>
        <p className="text-lg text-carbon-200">How predictions and strategy simulations are made, how well they have done, and where they fall short.</p>
      </header>

      <Section id="ratings" title="Rating model">
        <p>
          Every team and every driver has a rating with an uncertainty, updated after each race from finishing order, Bradley-Terry
          (Elo-style) pairwise: beating a higher-rated car moves ratings more than beating a lower one. A driver&apos;s strength is their
          team&apos;s car plus their own skill, so teammates are compared on equal machinery. Drivers with few races are pulled toward
          their team&apos;s level instead of producing extreme values.
        </p>
        <p>
          Between seasons ratings regress toward the field average and uncertainty grows. Regulation resets (2014, 2017, 2022 and 2026)
          are treated separately: car performance does not carry over a new rule set, but driver skill mostly does. In a reset season team
          ratings regress almost fully (95%) with wide uncertainty while driver ratings keep most of their value (20% regression), and the
          model learns twice as fast for the first four rounds, with qualifying weighted as the strongest early signal of the new order.
        </p>
        <p>
          Teams keep their history across renames through a lineage map (for example Sauber to Audi). A brand-new team with no lineage,
          such as Cadillac, starts at the field average with maximum uncertainty.
        </p>
      </Section>

      <Section id="simulation" title="Race simulation">
        <p>
          Each prediction runs 10,000 Monte Carlo races. Every simulated race draws a performance for each driver from their rating and its
          uncertainty, their grid position (worth more where overtaking is hard, and more per place near the front), plus race-day noise and retirements, then records the finishing order. Win, podium and points probabilities are the
          share of simulations where each happened, so they always sum correctly across the grid.
        </p>
        <p>
          Randomness is seeded and the seed, inputs and model version are stored with every prediction run. Rerunning the same model
          version on the same inputs reproduces the result exactly, and runs are never edited after the fact.
        </p>
        <p>
          A prediction&apos;s page can play its own simulation back, because the stored seed gives the same 10,000 races again. If you
          change the chance of rain or a safety car there, new races are run for you and kept apart from the published numbers.
        </p>
      </Section>

      <Section id="why" title="Why this prediction?">
        <p>
          A driver&apos;s simulated pace is their team&apos;s rating, their own rating and their grid place added together, so those three
          parts are shown exactly as the model used them. &quot;With an average team&quot;, &quot;with an average driver&quot; and
          &quot;without grid places&quot; are real reruns of the same races with that one input changed. They show what the model
          relies on. They don&apos;t prove what would happen on track.
        </p>
      </Section>

      <Section id="uncertainty" title="Uncertainty">
        <p>
          Probabilities are shown with 95% intervals. Intervals are wide early in a season, and widest after a regulation reset, then
          tighten as races accumulate. A forecast of rain widens them further.
        </p>
      </Section>

      <Section id="strategy" title="Strategy simulator">
        <p>
          Lap time is built from a base pace, a per-compound pace offset, tyre wear that grows with tyre age and falls off a cliff past the
          compound&apos;s life, the fuel load still on board, and small random noise per lap. Slicks in the wet (or wet tyres on a dry
          track) carry a large penalty. Each pit stop costs the chosen pit loss plus a little random variation.
        </p>
        <p>
          Safety cars and virtual safety cars are drawn at random; a stop made under one costs less time. All strategies in a comparison
          run against the same simulated races, so the differences between them are fair. &quot;Fastest in NN% of simulations&quot; is the
          share of those races in which that strategy beat every other one in the set. The sporting rules are enforced: a dry race must
          use two different dry compounds, at most five stops, and every stint must be at least one lap.
        </p>
        <p>
          The lap by lap view uses the same lap times without the random part. The pit loss starts at what a typical stop cost in the
          latest race at that circuit, where enough stops were timed. Tyre life and fuel are model settings you can change, not
          measurements. There is no traffic and no rivals in it, so a gap is between two plans, not two cars on track.
        </p>
        <p>
          We checked the settings against the laps of the 2025 and 2026 races. A stop behind a safety car saved 39% in the typical race
          (the model uses 40%), and medium tyres lost 0.042 seconds a lap (the model uses 0.045). Real races show smaller gaps
          between compounds than the model does, because drivers look after soft tyres and lean on hard ones. So treat a close
          result between compounds as undecided.
        </p>
      </Section>

      <Section id="ai" title="AI explanations">
        <p>
          The written explanation next to a strategy result can come from Claude. It is off unless configured, and the prompt contains only
          the simulation&apos;s numbers, so it cannot invent data the model did not produce. When AI is off, over its daily budget, slow
          or returns something malformed, a deterministic summary written from the same numbers is shown instead and labelled
          &quot;Auto-generated summary&quot;. The simulation result waits at most 10 seconds for the AI.
        </p>
      </Section>

      <Section id="backtest" title="Backtest">
        <p>
          The model is replayed walk-forward over 2014 to 2026: each race is predicted using only what was known before it, then scored.
          Regulation-reset seasons are scored separately from normal ones. For model 1.2.0 that gave a win Brier score of 0.0284 over 191
          normal-season races and 0.0305 over 84 reset-season races, with rank correlations of 0.800 and 0.822. A model change that makes
          these worse beyond a small tolerance fails CI.
        </p>
        <p>
          Across those 275 races the model&apos;s favourite after qualifying won 59% of the time. Always picking the pole-sitter would have
          won 55%, so at naming the winner the model is only a little better than pole position. What it adds is how likely each result is, for
          the whole field. Before qualifying, when the grid is only estimated, the favourite won 43% of the time. The settings were tuned on
          2014 to 2023 only; 2024 to 2026 were kept back as a final test, where the model also beat a simple forecast built from grid
          position alone.
        </p>
        <p>
          Model 1.0.0 was scored on a wrong starting grid, because qualifying positions were missing from its data. Its published scores
          were replaced when that was fixed in 1.1.0. Before 1.2.0, a brand-new team started far above the rest of the field, which made
          Cadillac&apos;s drivers favourites from the back of the grid at their first race in 2026.
        </p>
        <Backtests />
      </Section>

      <Section id="limitations" title="Limitations">
        <ul className="list-disc space-y-2 pl-5">
          <li>The backtest uses a rain probability of 0 for every race, because no historical weather forecasts are recorded. Wet-race behaviour is untested against history.</li>
          <li>
            Quality varies by season: the win Brier score ranges from 0.014 in 2023 to 0.034 in 2017. Giving every driver the same chance
            would score about 0.047. In 2025 and 2026 the pole-sitter still won more often than the model&apos;s favourite.
          </li>
          <li>Round 1 predictions made before qualifying use last season&apos;s entry list. New teams and line-up changes appear only once qualifying results are in.</li>
          <li>The starting grid is the qualifying order, so grid penalties are not included.</li>
          <li>Practice pace, car upgrades and team-specific reliability are not used: every car has the same chance of retiring.</li>
          <li>Track profiles (tyre wear, overtaking difficulty) are editorial estimates, not measured values.</li>
          <li>Predictions never claim accuracy beyond the published backtest above.</li>
        </ul>
      </Section>
    </section>
  );
}
