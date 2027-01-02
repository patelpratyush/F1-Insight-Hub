"use client";

import type { components } from "@f1/contract";
import Link from "@/components/link";
import type { GridDriver } from "@/lib/grid";
import { formatPct } from "./probability-bars";

export type Explanation = components["schemas"]["ExplanationOut"];
type Row = components["schemas"]["DriverExplanationOut"];

const PARTS = [
  { key: "team", name: "Car", about: "the team's rating" },
  { key: "driver", name: "Driver", about: "the driver's own rating, with the car taken out" },
  { key: "grid", name: "Grid slot", about: "the head start from where they line up" },
] as const;

const signed = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`;

/** One plain sentence from the largest parts. Every number behind it is on screen. */
export function summary(row: Row, name: string): string {
  const parts = PARTS.map((p) => ({ name: p.name.toLowerCase(), v: row[p.key] })).sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
  const words = parts.filter((p) => Math.abs(p.v) >= 0.15).map((p) => `the ${p.name} ${p.v > 0 ? "helps" : "costs"} (${signed(p.v)})`);
  if (words.length === 0) return `Nothing sets ${name} apart: car, driver and grid slot are all close to the field's average.`;
  return `For ${name}, ${words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words.at(-1)}` : words[0]}. That adds up to ${signed(row.pace)} against an average car.`;
}

/** What the model's own inputs contributed, worked out by running the model again rather than by a separate guess. */
export function WhyPanel({ explanation, cars, selected }: { explanation: Explanation; cars: GridDriver[]; selected: string }) {
  const row = explanation.drivers.find((d) => d.driver_ref === selected);
  const car = cars.find((c) => c.ref === selected);
  if (!row || !car) return null;
  const reach = Math.max(...explanation.drivers.flatMap((d) => PARTS.map((p) => Math.abs(d[p.key]))), 0.5);
  const swaps: [string, Row["base"]][] = [
    ["With an average car", row.average_team],
    ["With an average driver in this car", row.average_driver],
    ["If grid slots gave no advantage to anyone", row.no_grid],
  ];
  const places = (w: Row["base"]) => {
    const d = w.expected_position - row.base.expected_position;
    return Math.abs(d) < 0.05 ? "no change" : `${Math.abs(d).toFixed(1)} places ${d < 0 ? "better" : "worse"}`;
  };
  return (
    <section aria-labelledby="why" className="rounded-[14px] bg-carbon-800 p-5 md:p-6">
      <h2 id="why" className="condensed text-[26px] font-bold">Why this prediction?</h2>
      <p className="mt-1 max-w-3xl text-[17px] leading-relaxed">{summary(row, car.name)}</p>
      <div className="mt-5 grid gap-8 lg:grid-cols-2">
        <figure className="min-w-0">
          <figcaption className="condensed text-xl font-bold">What makes up the pace</figcaption>
          <ul className="mt-3 space-y-3">
            {PARTS.map((p) => {
              const v = row[p.key];
              const width = `${(Math.abs(v) / reach) * 50}%`;
              return (
                <li key={p.key}>
                  <div className="flex items-baseline justify-between gap-3">
                    <span><span className="font-semibold">{p.name}</span> <span className="text-[15px] text-carbon-500">{p.about}</span></span>
                    <span className="condensed text-xl font-bold tabular-nums">{signed(v)}</span>
                  </div>
                  <div aria-hidden className="relative mt-1 h-3 rounded bg-carbon-950">
                    <span className="absolute inset-y-[-3px] left-1/2 w-0.5 -translate-x-1/2 bg-carbon-500" />
                    <span className="absolute inset-y-0 rounded" style={{ width, background: v >= 0 ? "#5aa2f0" : "#f08a4b", ...(v >= 0 ? { left: "50%" } : { right: "50%" }) }} />
                  </div>
                </li>
              );
            })}
          </ul>
          <p className="mt-3 text-[15px] text-carbon-200">
            Rating points against the field&apos;s average: 1.0 means beating the other car about 73% of the time before race-day luck. Blue helps, orange
            costs, and the three add up exactly. {car.name}&apos;s rating rests on {row.races_seen} {row.races_seen === 1 ? "race" : "races"} and could be {row.spread.toFixed(2)} either way.
          </p>
        </figure>
        <div>
          <h3 className="condensed text-xl font-bold">Change one thing</h3>
          <table className="mt-3 w-full text-left tabular-nums">
            <caption className="sr-only">Win chance and average finish when one input is replaced</caption>
            <thead className="text-sm text-carbon-500">
              <tr><th scope="col" className="font-normal">Same races, but</th><th scope="col" className="px-2 text-right font-normal">Win</th><th scope="col" className="text-right font-normal">Average finish</th></tr>
            </thead>
            <tbody>
              <tr className="border-t border-carbon-950/60">
                <th scope="row" className="py-2.5 font-semibold">As predicted</th>
                <td className="condensed px-2 text-right text-lg">{formatPct(row.base.win_prob)}</td>
                <td className="condensed text-right text-lg">P{row.base.expected_position.toFixed(1)}</td>
              </tr>
              {swaps.map(([name, w]) => (
                <tr key={name} className="border-t border-carbon-950/60">
                  <th scope="row" className="py-2.5 pr-2 font-normal text-carbon-200">{name}</th>
                  <td className="condensed px-2 text-right text-lg">{formatPct(w.win_prob)}</td>
                  <td className="text-right"><span className="condensed text-lg">P{w.expected_position.toFixed(1)}</span>{" "}<span className="block text-xs text-carbon-500">{places(w)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-[15px] text-carbon-200">
            Each line runs {explanation.n.toLocaleString("en-GB")} of the prediction&apos;s own races again with one input replaced. The model doesn&apos;t know about upgrades, practice pace,
            penalties or a team&apos;s reliability. <Link href="/methodology#backtest" className="underline underline-offset-4 hover:text-white">How accurate has it been?</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
