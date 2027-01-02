import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CommandPaletteHost } from "./command-palette-host";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
Element.prototype.scrollIntoView = () => undefined; // not in jsdom
vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });

it("keeps what is typed while the search loads", async () => {
  render(<CommandPaletteHost apiBaseUrl="http://api.test" />);
  fireEvent.keyDown(document, { key: "k", ctrlKey: true });
  for (const key of ["N", "o", "r", "Shift"]) fireEvent.keyDown(document, { key });
  const input = await screen.findByPlaceholderText(/Search drivers/);
  await vi.waitFor(() => expect(input).toHaveValue("Nor"));
});

it("opens the search with one press, and closes it with another", async () => {
  render(<CommandPaletteHost apiBaseUrl="http://api.test" />);
  fireEvent.keyDown(document, { key: "k" });
  expect(screen.queryByPlaceholderText(/Search drivers/)).toBeNull();
  fireEvent.keyDown(document, { key: "k", ctrlKey: true });
  expect(await screen.findByPlaceholderText(/Search drivers/)).toBeVisible();
  fireEvent.keyDown(document, { key: "K", metaKey: true });
  await vi.waitFor(() => expect(screen.queryByPlaceholderText(/Search drivers/)).toBeNull());
});
