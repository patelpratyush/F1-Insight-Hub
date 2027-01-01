import type { TelemetryCorner, TelemetryLap } from "@f1/contract";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { forgetAnswers } from "@/lib/browser-api";
import type { GridDriver } from "@/lib/grid";
import { ReplayClock } from "@/lib/replay-clock";
import { CircuitLine } from "@/three/circuit/circuit-line";
import { oval, OVAL_M, steadyLap } from "@/three/replay/fixtures";
import { positionGap, ReplayLap } from "@/three/replay/lap-data";
import { CornerPanel } from "./corner-panel";
import { Hud, HUD_PRESETS } from "./hud";
import { cornerName, entries, gapText } from "./model";
import { Transport } from "./transport";
import { quickestPair, useReplayData } from "./use-replay-data";

const driver = (ref: string, code: string, teamRef: string, color: string): GridDriver => ({ ref, code, name: ref, number: 1, teamRef, teamName: teamRef, color });
const GRID = [driver("norris", "NOR", "mclaren", "#ff8000"), driver("piastri", "PIA", "mclaren", "#ff8000"), driver("verstappen", "VER", "red_bull", "#3671c6")];
const lapRow = (ref: string, lap_number: number, lap_time_ms: number | null, valid = true) =>
  ({ driver: { ref, code: ref.slice(0, 3).toUpperCase(), given_name: "", family_name: ref, number: null, id: ref }, lap_number, lap_time_ms, valid }) as unknown as TelemetryLap;
const make = (seconds: number) => {
  const { channels, path } = steadyLap(seconds);
  return new ReplayLap(channels, path, "SOFT");
};
const [lapA, lapB] = [make(80), make(82)];
const gapAt = positionGap(lapA, lapB);
const [norris, verstappen] = entries({ driver: "norris", lap: 5 }, { driver: "verstappen", lap: 7 }, GRID, null) as [ReturnType<typeof entries>[0], NonNullable<ReturnType<typeof entries>[1]>];

describe("who is who", () => {
  it("tells team-mates apart by colour and livery", () => {
    const [a, b] = entries({ driver: "norris", lap: 5 }, { driver: "piastri", lap: 5 }, GRID, null);
    expect(b!.color).not.toBe(a.color);
    expect(b!.livery.primary).not.toBe(a.livery.primary);
  });
  it("tells one driver's two laps apart by lap number", () => {
    const [a, b] = entries({ driver: "norris", lap: 5 }, { driver: "norris", lap: 9 }, GRID, null);
    expect([a.label, b!.label]).toEqual(["NOR L5", "NOR L9"]);
  });
  it("copes with a driver who isn't on the grid list", () => {
    expect(entries({ driver: "jack_doohan", lap: 1 }, null, GRID, null)[0]).toMatchObject({ code: "DOO", number: null });
  });
  it("words the gap from time_b - time_a: positive means a is ahead", () => {
    expect(gapText(() => 0.25, 0, "NOR", "VER")).toBe("NOR ahead by 0.250 s");
    expect(gapText(() => -0.25, 0, "NOR", "VER")).toBe("VER ahead by 0.250 s");
    expect(gapText(() => 0.0001, 0, "NOR", "VER")).toBe("Level");
  });
  it("names a chicane by its first and last corner", () => expect([cornerName({ numbers: [4], turns: [] }, false), cornerName({ numbers: [5, 6, 7], turns: [] }, false)]).toEqual(["Corner 4", "Corners 5–7"]));
  it("says Turn only for the circuit's own numbers", () => {
    expect(cornerName({ numbers: [3], turns: [4, 5] }, true)).toBe("Turns 4–5");
    expect(cornerName({ numbers: [3], turns: [] }, true)).toBe("Unnumbered bend");
  });
});

describe("quickestPair", () => {
  it("takes the best valid lap of the two quickest drivers", () => {
    const laps = [lapRow("norris", 3, 80_100), lapRow("norris", 5, 80_000), lapRow("verstappen", 4, 79_000, false), lapRow("verstappen", 7, 80_300), lapRow("piastri", 2, null)];
    expect(quickestPair(laps)).toEqual([{ driver: "norris", lap: 5 }, { driver: "verstappen", lap: 7 }]);
  });
  it("shows one car when only one driver set a time, and nothing when none did", () => {
    expect(quickestPair([lapRow("norris", 5, 80_000)])).toEqual([{ driver: "norris", lap: 5 }, null]);
    expect(quickestPair([lapRow("norris", 5, null)])).toBeNull();
  });
});

describe("Hud", () => {
  const line = new CircuitLine(oval());
  const base = { gapAt, line, laps: [lapA, lapB] as [ReplayLap, ReplayLap], names: [norris, verstappen] as [typeof norris, typeof verstappen], focus: 0 as const, split: false };
  const slot = (el: HTMLElement, key: string) => el.querySelector(`[data-h="${key}"]`)?.textContent;

  it("reads both laps at the clock's moment and follows it without React", () => {
    const clock = new ReplayClock(80_000);
    const { container } = render(<Hud {...base} clock={clock} sync="time" parts={new Set(HUD_PRESETS.full)} />);
    act(() => clock.seek(40_000));
    expect(slot(container, "time")).toBe("40.000");
    expect(slot(container, "0.speed")).toBe(String(Math.round((OVAL_M / 80) * 3.6)));
    expect(slot(container, "sector")).toBe("Sector 2");
    expect(slot(container, "gap")).toBe("NOR +1.000");
    expect(slot(container, "distance")).toBe(`${Math.round(OVAL_M / 2)} m`);
  });
  it("lined up by distance, compares speed at the same place", () => {
    const clock = new ReplayClock(80_000);
    const { container } = render(<Hud {...base} clock={clock} sync="distance" parts={new Set(HUD_PRESETS.full)} />);
    act(() => clock.seek(40_000));
    expect(slot(container, "gap")).toBe("NOR +1.000");
    expect(slot(container, "gap2")).toMatch(/^NOR \d+ km\/h faster here$/);
  });
  it("shows nothing when hidden", () => {
    const { container } = render(<Hud {...base} clock={new ReplayClock(80_000)} sync="time" parts={new Set(HUD_PRESETS.hidden)} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("Transport", () => {
  const { channels } = steadyLap(80);
  const compare = { distance_m: channels.time_s, a: channels, b: steadyLap(82).channels, delta_s: [], truncated: false, quality: "good" as const };
  const segments = [{ id: "sector0", label: "Sector 1", start: 0, end: 24_000 }, { id: "sector1", label: "Sector 2", start: 24_000, end: 80_000 }];
  const show = () => {
    const clock = new ReplayClock(80_000);
    render(<Transport clock={clock} compare={compare} gapAt={gapAt} labels={["NOR", "VER"]} segments={segments} />);
    return clock;
  };
  const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

  it("steps between samples and sectors", () => {
    const clock = show();
    press("Next sample");
    expect(clock.t).toBeCloseTo(80_000 / 120, 3);
    press("Previous sample");
    expect(clock.t).toBe(0);
    press("Next sector");
    expect(clock.t).toBe(24_000);
    expect(screen.getByTestId("replay-time")).toHaveTextContent("24.000");
    expect(screen.getByTestId("replay-gap")).toHaveTextContent("NOR ahead by 0.600 s");
    press("Previous sector");
    expect(clock.t).toBe(0);
  });
  it("repeats a sector and slows down", () => {
    const clock = show();
    fireEvent.change(screen.getByRole("combobox", { name: "Repeat" }), { target: { value: "sector1" } });
    expect(clock.getStatus().loop).toMatchObject({ start: 24_000, end: 80_000 });
    expect(clock.t).toBe(24_000);
    fireEvent.change(screen.getByRole("combobox", { name: "Speed" }), { target: { value: "0.1" } });
    expect(clock.getStatus().speed).toBe(0.1);
  });
  it("moves with the scrubber, which reads out as a lap time", () => {
    const clock = show();
    const slider = screen.getByRole("slider", { name: "Replay position" });
    fireEvent.change(slider, { target: { value: "61500" } });
    expect(clock.t).toBe(61_500);
    expect(slider).toHaveAttribute("aria-valuetext", "1:01.500 of 1:20.000");
  });
});

describe("CornerPanel", () => {
  const side = { entry_kph: 300, min_kph: 120, min_at_m: 557, exit_kph: 280, gear_at_min: 3, brake_start_m: 450, brake_s: 1.2, throttle_on_m: 600, full_throttle_m: null, time_s: 9, resolution_m: 12 };
  const corner = (delta_s: number, reliable = true): TelemetryCorner => ({ numbers: [1], turns: [], apex_m: 557, start_m: 300, end_m: 800, a: side, b: { ...side, time_s: 9 + delta_s }, delta_s, reliable, notes: [] });
  it("credits the right driver, and nobody when the position data is missing", () => {
    const onWatch = vi.fn();
    render(<CornerPanel official={false} corners={[corner(0.12), corner(-0.08), corner(0.5, false)]} names={[norris, verstappen]} laps={[lapA, lapB]} selected={0} onSelect={vi.fn()} onWatch={onWatch} canWatch />);
    expect(screen.getByText("NOR gains 0.120 s")).toBeInTheDocument();
    expect(screen.getByText("VER gains 0.080 s")).toBeInTheDocument();
    expect(screen.getByText("Position data missing")).toBeInTheDocument();
    expect(screen.getAllByText("107 m before the apex")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Watch it at quarter speed" }));
    expect(onWatch).toHaveBeenCalledWith(0);
  });
});

describe("useReplayData", () => {
  afterEach(() => void (vi.unstubAllGlobals(), forgetAnswers()));
  const source = { apiBaseUrl: "http://api.test", season: 2024, round: 5, session: "Q" };
  const { channels, path } = steadyLap(80);
  const compare = { distance_m: channels.time_s, a: channels, b: channels, delta_s: channels.time_s.map(() => 0), truncated: false, quality: "good" };
  const answer = (routes: Record<string, [number, unknown]>) =>
    vi.stubGlobal("fetch", vi.fn(async (r: Request) => {
      const [status, body] = routes[new URL(r.url).pathname.split("/").at(-1)!] ?? [404, { title: "Not Found" }];
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": status >= 400 ? "application/problem+json" : "application/json" } });
    }));
  const pair = [{ driver: "norris", lap: 5 }, { driver: "verstappen", lap: 7 }] as const;

  it("loads the laps, then the circuit around them", async () => {
    answer({ laps: [200, { laps: [] }], compare: [200, compare], track: [200, { x: [0, 1], y: [0, 1] }], circuit: [200, oval()], path: [200, path], corners: [200, { corners: [] }] });
    const { result } = renderHook(() => useReplayData(source, ...pair));
    await waitFor(() => expect(result.current.load).toMatchObject({ kind: "ready", place: { circuit: { length_m: OVAL_M } } }));
  });
  it("keeps the 2D replay when the circuit can't be rebuilt, and says why", async () => {
    answer({ laps: [200, { laps: [] }], compare: [200, compare], track: [200, { x: [0, 1], y: [0, 1] }], circuit: [404, { title: "Not Found", detail: "Not enough laps to draw this circuit" }] });
    const { result } = renderHook(() => useReplayData(source, ...pair));
    await waitFor(() => expect(result.current.load).toMatchObject({ kind: "ready", place: "Not enough laps to draw this circuit" }));
  });
  it("picks the quickest laps when none were asked for", async () => {
    answer({ laps: [200, { laps: [lapRow("norris", 5, 80_000), lapRow("verstappen", 7, 80_300)] }], compare: [200, compare], track: [200, { x: [0, 1], y: [0, 1] }] });
    const { result } = renderHook(() => useReplayData(source, null, null));
    await waitFor(() => expect(result.current.load).toMatchObject({ kind: "ready", a: { driver: "norris" }, b: { driver: "verstappen" } }));
  });
  it.each([[202, "processing"], [503, "disabled"], [500, "error"]] as const)("turns HTTP %i into %s", async (status, kind) => {
    answer({ laps: [status, { title: "x" }], compare: [status, { title: "x" }], track: [status, { title: "x" }] });
    const { result } = renderHook(() => useReplayData(source, ...pair));
    await waitFor(() => expect(result.current.load.kind).toBe(kind));
  });
  it("says that a session has to wait for OpenF1, and doesn't keep asking", async () => {
    answer({ laps: [202, { status: "waiting" }] });
    const { result } = renderHook(() => useReplayData(source, null, null));
    await waitFor(() => expect(result.current.load.kind).toBe("waiting"));
  });
  it("loads by itself when the API is back", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      answer({ laps: [500, { title: "x" }], compare: [500, { title: "x" }], track: [500, { title: "x" }] });
      const { result } = renderHook(() => useReplayData(source, ...pair));
      await waitFor(() => expect(result.current.load.kind).toBe("error"));
      answer({ laps: [200, { laps: [] }], compare: [200, compare], track: [200, { x: [0, 1], y: [0, 1] }] });
      await act(() => vi.advanceTimersByTimeAsync(45_000));
      await waitFor(() => expect(result.current.load.kind).toBe("ready"));
    } finally {
      vi.useRealTimers();
    }
  });
  it("passes on why a session has no laps", async () => {
    answer({ laps: [404, { title: "No lap data for this session", detail: "OpenF1 has none" }] });
    const { result } = renderHook(() => useReplayData(source, null, null));
    await waitFor(() => expect(result.current.load).toEqual({ kind: "error", message: "OpenF1 has none" }));
  });
});
