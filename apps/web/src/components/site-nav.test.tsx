import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const pathname = vi.hoisted(() => ({ value: "/" }));
vi.mock("next/navigation", () => ({ usePathname: () => pathname.value }));

import { MobileTabBar, SiteHeader } from "./site-nav";

describe("SiteHeader", () => {
  it("shows the main sections as tabs and marks the current one", () => {
    pathname.value = "/standings";
    render(<SiteHeader />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const label of ["Home", "Calendar", "Standings", "Telemetry", "Predictions", "Strategy", "Fantasy", "News"]) {
      expect(within(nav).getByRole("link", { name: label })).toBeInTheDocument();
    }
    expect(within(nav).getByRole("link", { name: "Standings" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Home" })).not.toHaveAttribute("aria-current");
  });

  it("marks a section current on its sub-pages", () => {
    pathname.value = "/telemetry/2025/1/R";
    render(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Telemetry" })).toHaveAttribute("aria-current", "page");
  });
});

describe("MobileTabBar", () => {
  it("has four sections plus a More menu holding the rest", () => {
    pathname.value = "/";
    render(<MobileTabBar />);
    const bar = screen.getByRole("navigation", { name: "Sections" });
    const links = within(bar).getAllByRole("link").map((a) => a.textContent);
    expect(links.slice(0, 4)).toEqual(["Home", "Calendar", "Standings", "Telemetry"]);
    expect(within(bar).getByText("More")).toBeInTheDocument();
    for (const label of ["Predictions", "Strategy", "Fantasy", "News", "Favorites", "Settings"]) {
      expect(within(bar).getByRole("link", { name: label })).toBeInTheDocument();
    }
  });
});
