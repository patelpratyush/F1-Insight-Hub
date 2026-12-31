import type { TelemetryLap } from "@f1/contract";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { LapPickers } from "./lap-pickers";
import { entries } from "./model";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }), usePathname: () => "/replay/2026/6" }));

const lap = (ref: string, n: number, ms: number) =>
  ({ driver: { ref, code: ref.slice(0, 3).toUpperCase(), given_name: "A", family_name: ref, number: n }, lap_number: n, lap_time_ms: ms, valid: true }) as unknown as TelemetryLap;
const laps = [lap("antonelli", 27, 72051), lap("verstappen", 25, 72094), lap("hamilton", 27, 72210)];
const [a, b] = entries({ driver: "antonelli", lap: 27 }, { driver: "verstappen", lap: 25 }, [], laps);
const on = { a: a.ref, b: b!.ref };

it("follows the choice while its laps are still loading", async () => {
  const view = render(<LapPickers laps={laps} a={a} b={b} chosen={on} session="Q" />);
  expect(screen.getByRole("status").textContent).toBe("");
  await act(async () => { fireEvent.change(screen.getByLabelText("First car driver"), { target: { value: "hamilton" } }); });
  expect(replace).toHaveBeenCalledWith("/replay/2026/6?session=Q&a=hamilton:27&b=verstappen:25", { scroll: false });

  // The address has changed; the old laps are still on show.
  view.rerender(<LapPickers laps={laps} a={a} b={b} chosen={{ ...on, a: { driver: "hamilton", lap: 27 } }} session="Q" />);
  expect((screen.getByLabelText("First car driver") as HTMLSelectElement).value).toBe("hamilton");
  expect(screen.getByRole("status").textContent).toBe("Loading the lap");
});
