import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RaceSummary } from "@f1/contract";
import { CalendarGrid, SessionList } from "./calendar-grid";

describe("SessionList", () => {
  it("links a live session to the live race centre", () => {
    render(<SessionList sessions={[{ type: "R", starts_at: "2025-03-16T04:00:00Z", status: "live", openf1_session_key: 9158 }]} />);
    expect(screen.getByRole("link", { name: /Watch live/ })).toHaveAttribute("href", "/live/9158");
  });
  it("shows live without a link until the OpenF1 key is known", () => {
    render(<SessionList sessions={[{ type: "R", starts_at: "2025-03-16T04:00:00Z", status: "live", openf1_session_key: null }]} />);
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });
  it("does not link finished sessions", () => {
    render(<SessionList sessions={[{ type: "R", starts_at: "2025-03-16T04:00:00Z", status: "finished", openf1_session_key: 9158 }]} />);
    expect(screen.queryByRole("link")).toBeNull();
  });
});

const race = (round: number, date: string): RaceSummary => ({
  season: 2026, round, name: `Race ${round}`, race_date: date, circuit: null,
  sessions: [{ type: "R", starts_at: `${date}T05:00:00Z`, status: "scheduled" }],
});

describe("CalendarGrid", () => {
  it("opens up only the next race, with its sessions", () => {
    render(<CalendarGrid races={[race(1, "2026-03-08"), race(2, "2026-03-15")]} now={new Date("2026-03-10T00:00:00Z")} />);
    expect(screen.getByRole("heading", { name: "Race 2" })).toBeInTheDocument();
    expect(screen.getByText("Next race")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Race 1" })).toHaveAttribute("href", "/races/2026/1");
    expect(screen.getByText("Sun 8 Mar")).toBeInTheDocument();
    expect(screen.getAllByText("Race")).toHaveLength(1); // session list only under the next race
  });
  it("highlights nothing once the season is over", () => {
    render(<CalendarGrid races={[race(1, "2026-03-08")]} now={new Date("2026-12-01T00:00:00Z")} />);
    expect(screen.queryByText("Next race")).toBeNull();
  });
});
