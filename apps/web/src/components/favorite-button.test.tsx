import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const toggleFavorite = vi.fn();
vi.mock("@/lib/actions", () => ({ toggleFavorite: (...a: unknown[]) => toggleFavorite(...a) }));
vi.mock("next/navigation", () => ({ usePathname: () => "/drivers/norris" }));

import { FavoriteButton } from "./favorite-button";

beforeEach(() => {
  toggleFavorite.mockReset();
});

describe("FavoriteButton", () => {
  it("links anonymous users to sign-in with next", () => {
    render(<FavoriteButton kind="driver" itemRef="norris" label="Lando Norris" initial={false} signedIn={false} />);
    expect(screen.getByRole("link", { name: /Favorite/ })).toHaveAttribute("href", "/sign-in?next=%2Fdrivers%2Fnorris");
  });

  it("toggles optimistically and calls the action", async () => {
    let resolve: (v: { ok: true }) => void = () => {};
    toggleFavorite.mockReturnValue(new Promise((r) => { resolve = r; }));
    render(<FavoriteButton kind="driver" itemRef="norris" label="Lando Norris" initial={false} signedIn />);
    const button = screen.getByRole("button", { name: "Favorite Lando Norris" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-pressed", "true");
    expect(toggleFavorite).toHaveBeenCalledWith("driver", "norris", true);
    await act(async () => resolve({ ok: true }));
    expect(button).toHaveAttribute("aria-pressed", "true");
  });

  it("rolls back and shows an error when the action fails", async () => {
    toggleFavorite.mockResolvedValue({ ok: false, error: "nope" });
    render(<FavoriteButton kind="team" itemRef="mclaren" label="McLaren" initial signedIn />);
    const button = screen.getByRole("button", { name: "Favorite McLaren" });
    await act(async () => fireEvent.click(button));
    expect(toggleFavorite).toHaveBeenCalledWith("team", "mclaren", false);
    expect(button).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("alert")).toHaveTextContent(/Couldn't update/);
  });

  it("rolls back when the action throws", async () => {
    toggleFavorite.mockImplementation(async () => { throw new Error("network"); });
    render(<FavoriteButton kind="race" itemRef="2025-8" label="Monaco" initial={false} signedIn />);
    const button = screen.getByRole("button", { name: "Favorite Monaco" });
    await act(async () => fireEvent.click(button));
    expect(button).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
