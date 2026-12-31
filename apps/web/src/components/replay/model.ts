import type { TelemetryCircuit, TelemetryLap } from "@f1/contract";
import type { LapRef } from "@/lib/compare-url";
import type { GridDriver } from "@/lib/grid";
import { formatLapTime } from "@/lib/format";
import { contrastLivery, liveryFor, luminance, mix, NEUTRAL_TEAM_COLOR } from "@/three/car/livery";
import type { Livery } from "@/three/types";
import type { GapAt } from "@/three/replay/lap-data";

/** Who a lap belongs to, how to write it and which colour stands for it. */
export interface Entry {
  ref: LapRef;
  code: string;
  /** The code, with the lap number when both laps are the same driver's. */
  label: string;
  name: string;
  team: string;
  number: number | null;
  color: string;
  livery: Livery;
  lap: TelemetryLap | null;
}

const guess = (ref: string) => (ref.split("_").at(-1) ?? ref).slice(0, 3).toUpperCase();

/** A colour that reads on the dark page: very dark team colours are lifted. */
const readable = (hex: string) => (luminance(hex) < 0.09 ? mix(hex, "#ffffff", 0.35) : hex);

export function entries(a: LapRef, b: LapRef | null, drivers: readonly GridDriver[], laps: readonly TelemetryLap[] | null): [Entry, Entry | null] {
  const make = (ref: LapRef): Entry => {
    const d = drivers.find((x) => x.ref === ref.driver);
    const lap = laps?.find((l) => l.driver.ref === ref.driver && l.lap_number === ref.lap) ?? null;
    const code = d?.code ?? lap?.driver.code ?? guess(ref.driver);
    return {
      ref, code, label: code, lap,
      name: d?.name ?? (lap ? `${lap.driver.given_name} ${lap.driver.family_name}` : code),
      team: d?.teamName ?? "",
      number: d?.number ?? lap?.driver.number ?? null,
      color: readable(d?.color ?? NEUTRAL_TEAM_COLOR),
      livery: liveryFor(d?.teamRef, d?.color),
    };
  };
  const first = make(a);
  if (!b) return [first, null];
  const second = make(b);
  if (a.driver === b.driver) {
    first.label = `${first.code} L${a.lap}`;
    second.label = `${second.code} L${b.lap}`;
  }
  if (first.color.toLowerCase() === second.color.toLowerCase()) {
    second.color = luminance(second.color) > 0.55 ? "#8fa3bf" : "#f5f5f7"; // team-mates: white, or blue-grey when the team is pale
    second.livery = contrastLivery(second.livery);
  }
  return [first, second];
}

/** "VER ahead by 0.100 s" at `ms` on the clock. */
export function gapText(gapAt: GapAt, ms: number, a: string, b: string): string {
  const gap = gapAt(ms / 1000);
  return Math.abs(gap) < 0.0005 ? "Level" : `${gap > 0 ? a : b} ahead by ${Math.abs(gap).toFixed(3)} s`;
}

export const clockText = (ms: number) => formatLapTime(Math.round(ms));

const named = (one: string, n: readonly number[]) => (n.length > 1 ? `${one}s ${n[0]}–${n.at(-1)}` : `${one} ${n[0]}`);

/** "Turn 5" is the circuit's own number. "Corner 5" is our count from the start line, used when the circuit's numbers aren't known. */
export const cornerName = (c: { numbers: readonly number[]; turns: readonly number[] }, official: boolean) =>
  c.turns.length > 0 ? named("Turn", c.turns) : official ? "Unnumbered bend" : named("Corner", c.numbers);

const PLACE = { permanent: "a permanent circuit", street: "a street circuit", hybrid: "a circuit that mixes roads and purpose-built track" };

/** The kind of place the generic scenery is drawn for. */
export const circuitKind = (setting: TelemetryCircuit["setting"]) =>
  setting ? `${PLACE[setting.kind]}${setting.surroundings === "desert" ? " in a desert" : ""}` : "a typical circuit";
