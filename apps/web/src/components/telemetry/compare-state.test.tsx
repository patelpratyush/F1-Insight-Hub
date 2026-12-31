import type { TelemetryLap } from "@f1/contract";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { Suspense, use, useState } from "react";
import { expect, it, vi } from "vitest";
import { parseCompare, type Selection } from "@/lib/compare-url";
import { CompareState } from "./compare-state";

const router = { replace: (url: string) => void url };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/telemetry/2026/6/Q" }));

const lap = (n: number) =>
  ({ driver: { ref: "norris", code: "NOR", given_name: "Lando", family_name: "Norris", number: 1 }, lap_number: n, lap_time_ms: 72_000 + n, sectors_ms: [1, 2, 3], sector_colors: [], valid: true, compound: null, pit_in: false, pit_out: false }) as unknown as TelemetryLap;
const laps = [lap(1), lap(2)];

it("adds a second lap to the first while the first is still loading", async () => {
  const asked: string[] = [];
  /** As Next does it: the old page stays until the new one has loaded. Here it never does. */
  function Page() {
    const [next, setNext] = useState<Promise<Selection> | null>(null);
    router.replace = (url) => {
      asked.push(url);
      setNext(new Promise(() => {}));
    };
    return <CompareState laps={laps} selected={next ? use(next) : parseCompare(new URLSearchParams())} />;
  }
  render(<Suspense fallback="gone"><Page /></Suspense>);
  await act(async () => { fireEvent.click(screen.getByRole("row", { name: "NOR Lap 1" })); });
  expect(screen.getByRole("row", { name: "NOR Lap 1" }).getAttribute("aria-selected")).toBe("true"); // at once
  await act(async () => { fireEvent.click(screen.getByRole("row", { name: "NOR Lap 2" })); });
  expect(asked).toEqual(["/telemetry/2026/6/Q?a=norris:1", "/telemetry/2026/6/Q?a=norris:1&b=norris:2"]);
});
