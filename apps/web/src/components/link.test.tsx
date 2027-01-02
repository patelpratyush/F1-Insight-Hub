import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import Link from "./link";

const shown = vi.hoisted(() => vi.fn());
vi.mock("next/link", () => ({ default: ({ prefetch, ...props }: { prefetch?: unknown }) => { shown(prefetch); return <a {...props} />; } }));
beforeEach(() => shown.mockClear());

it("loads nothing ahead until it is pointed at or focused", () => {
  render(<Link href="/drivers/norris">Norris</Link>);
  expect(shown).toHaveBeenLastCalledWith(false);
  fireEvent.pointerEnter(screen.getByRole("link"));
  expect(shown).toHaveBeenLastCalledWith(null); // Next's own choice of how much
});

it("does so for the keyboard too, and still calls the page's own handler", () => {
  const onFocus = vi.fn();
  render(<Link href="/drivers/norris" onFocus={onFocus}>Norris</Link>);
  fireEvent.focus(screen.getByRole("link"));
  expect(shown).toHaveBeenLastCalledWith(null);
  expect(onFocus).toHaveBeenCalledTimes(1);
});

it("never loads a page ahead that needs an account", () => {
  render(<Link href="/favorites" prefetch={false}>Favorites</Link>);
  fireEvent.pointerEnter(screen.getByRole("link"));
  expect(shown).toHaveBeenLastCalledWith(false);
});
