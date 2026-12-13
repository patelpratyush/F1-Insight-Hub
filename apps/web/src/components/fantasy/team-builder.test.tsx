import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { components } from "@f1/contract";
import { TeamBuilder, type SaveResult } from "./team-builder";
import { remainingMs, skewOffsetMs } from "./lock-countdown";

type State = components["schemas"]["FantasyTeamState"];

const DRIVERS = ["Ada", "Ben", "Cy", "Dee", "Eve", "Fay", "Gus"];
const state = (over: Partial<State> = {}): State => ({
  season: 2026,
  round: 3,
  locks_at: "2099-01-01T00:00:00Z",
  locked: false,
  budget: 1000,
  team: null,
  prices: {
    season: 2026,
    round: 3,
    drivers: DRIVERS.map((n, i) => ({ ref: n.toLowerCase(), name: n, price: i === 6 ? 300 : 150 })),
    constructors: [
      { ref: "red", name: "Red", price: 125 },
      { ref: "blue", name: "Blue", price: 125 },
      { ref: "green", name: "Green", price: 80 },
    ],
  },
  ...over,
});

const card = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name},`) });
const pick = (...names: string[]) => names.forEach((n) => fireEvent.click(card(n)));
const noSave = vi.fn(async (): Promise<SaveResult> => ({ ok: true, state: state() }));

describe("TeamBuilder", () => {
  it("cannot select a sixth driver", () => {
    render(<TeamBuilder state={state()} serverDate={null} save={noSave} />);
    pick("Ada", "Ben", "Cy", "Dee", "Eve");
    expect(card("Fay")).toBeDisabled();
    expect(card("Ada")).toHaveAttribute("aria-pressed", "true");
    expect(card("Fay")).toHaveAccessibleDescription(/5 drivers already picked/);
  });

  it("deselect restores budget", () => {
    render(<TeamBuilder state={state()} serverDate={null} save={noSave} />);
    expect(screen.getByText("100.0M left")).toBeInTheDocument();
    pick("Ada");
    expect(screen.getByText("85.0M left")).toBeInTheDocument();
    pick("Ada");
    expect(screen.getByText("100.0M left")).toBeInTheDocument();
  });

  it("captain must be a selected driver and clears when that driver is removed", () => {
    render(<TeamBuilder state={state()} serverDate={null} save={noSave} />);
    expect(screen.queryByRole("radio", { name: "Captain Ada" })).toBeNull();
    pick("Ada", "Ben");
    fireEvent.click(screen.getByRole("radio", { name: "Captain Ada" }));
    expect(screen.getByRole("radio", { name: "Captain Ada" })).toBeChecked();
    pick("Ada");
    expect(screen.queryByRole("radio", { name: "Captain Ada" })).toBeNull();
    expect(screen.getByRole("radio", { name: "Captain Ben" })).not.toBeChecked();
  });

  it("over budget disables save with an explanation", () => {
    render(<TeamBuilder state={state()} serverDate={null} save={noSave} />);
    pick("Ada", "Ben", "Cy", "Dee", "Gus", "Red", "Blue");
    fireEvent.click(screen.getByRole("radio", { name: "Captain Ada" }));
    fireEvent.change(screen.getByLabelText("Team name"), { target: { value: "Box Box" } });
    const save = screen.getByRole("button", { name: "Save team" });
    expect(save).toBeDisabled();
    expect(save).toHaveAccessibleDescription(/over the 100.0M budget/i);
    expect(screen.getByText(/-15.0M left/)).toHaveClass("text-brand");
  });

  it("saves a valid team and announces it", async () => {
    const save = vi.fn(async (): Promise<SaveResult> => ({ ok: true, state: state() }));
    render(<TeamBuilder state={state()} serverDate={null} save={save} />);
    pick("Ada", "Ben", "Cy", "Dee", "Eve", "Red", "Blue");
    fireEvent.click(screen.getByRole("radio", { name: "Captain Cy" }));
    fireEvent.change(screen.getByLabelText("Team name"), { target: { value: "Box Box" } });
    fireEvent.click(screen.getByRole("button", { name: "Save team" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Team saved"));
    expect(save).toHaveBeenCalledWith({
      season: 2026,
      name: "Box Box",
      driver_refs: ["ada", "ben", "cy", "dee", "eve"],
      constructor_refs: ["red", "blue"],
      captain_ref: "cy",
    });
  });

  it("rolls back and locks on a 409 LOCKED", async () => {
    const saved = state({
      team: { name: "Mine", driver_refs: ["ada", "ben", "cy", "dee", "eve"], constructor_refs: ["red", "blue"], captain_ref: "ada", cost: 1000 },
    });
    const save = vi.fn(async (): Promise<SaveResult> => ({ ok: false, status: 409, code: "LOCKED", detail: null, locks_at: "2026-03-01T00:00:00Z" }));
    render(<TeamBuilder state={saved} serverDate={null} save={save} />);
    fireEvent.click(screen.getByRole("radio", { name: "Captain Ben" }));
    fireEvent.click(screen.getByRole("button", { name: "Save team" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Picks are locked/));
    expect(screen.getByRole("radio", { name: "Captain Ada" })).toBeChecked();
    expect(card("Fay")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save team" })).toBeDisabled();
  });

  it("locked state is read-only with a banner", () => {
    const saved = state({
      locked: true,
      team: { name: "Mine", driver_refs: ["ada", "ben", "cy", "dee", "eve"], constructor_refs: ["red", "blue"], captain_ref: "ada", cost: 1000 },
    });
    render(<TeamBuilder state={saved} serverDate={null} save={noSave} />);
    expect(screen.getByText(/Picks locked for round 3/)).toBeInTheDocument();
    expect(card("Ada")).toBeDisabled();
    expect(screen.getByLabelText("Team name")).toHaveAttribute("readonly");
    expect(screen.getByRole("button", { name: "Save team" })).toBeDisabled();
  });

  it("is keyboard operable: cards are native buttons", () => {
    render(<TeamBuilder state={state()} serverDate={null} save={noSave} />);
    const ada = card("Ada");
    expect(ada.tagName).toBe("BUTTON");
    ada.focus();
    expect(ada).toHaveFocus();
    act(() => ada.click()); // Enter/Space on a native button dispatches click
    expect(ada).toHaveAttribute("aria-pressed", "true");
  });
});

describe("lock countdown", () => {
  it("corrects client clock skew with the server Date header", () => {
    // Client clock is one hour slow compared with the server.
    const clientNow = Date.parse("2026-03-01T11:00:00Z");
    const offset = skewOffsetMs("Sun, 01 Mar 2026 12:00:00 GMT", clientNow);
    expect(offset).toBe(3_600_000);
    expect(remainingMs("2026-03-01T12:30:00Z", clientNow + offset)).toBe(30 * 60_000);
    expect(remainingMs("2026-03-01T12:30:00Z", Date.parse("2026-03-01T13:00:00Z"))).toBe(0);
    expect(skewOffsetMs(null, clientNow)).toBe(0);
  });
});
