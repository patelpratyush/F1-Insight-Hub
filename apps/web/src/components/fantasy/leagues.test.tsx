import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { components } from "@f1/contract";
import { JoinLeagueForm, normaliseInviteCode, type JoinResult } from "./join-league-form";
import { Leaderboard } from "./leaderboard";
import { LeagueInvite, LeagueList } from "./league-card";

type Board = components["schemas"]["Leaderboard"];
type Entry = components["schemas"]["LeaderboardEntry"];
type LeagueOut = components["schemas"]["LeagueOut"];

const entry = (rank: number, team: string, trend: Entry["trend"] = "same"): Entry => ({
  rank, team_name: team, user_display: `${team} owner`, total: 100 - rank, last_round: 10, trend,
});
const board = (over: Partial<Board> = {}): Board => ({
  season: 2026, scope: "global", page: 1, page_size: 50, total_entries: 3,
  entries: [entry(1, "Alpha", "up"), entry(2, "Bravo", "down"), entry(3, "Charlie")],
  me: entry(2, "Bravo", "down"), updated_at: "2026-03-01T12:00:00Z", ...over,
});
const league = (over: Partial<LeagueOut> = {}): LeagueOut => ({
  id: "11111111-1111-1111-1111-111111111111", name: "Pit Wall", season: 2026, invite_code: "ABCDEFGH",
  is_owner: true, member_count: 3, max_members: 50, created_at: "2026-01-01T00:00:00Z", ...over,
});

describe("invite codes", () => {
  it("normalises input: trim, uppercase, strip spaces and dashes", () => {
    expect(normaliseInviteCode("  ab-cd ef gh ")).toBe("ABCDEFGH");
  });

  it("sends the normalised code and shows a generic error on a bad invite", async () => {
    const join = vi.fn(async (): Promise<JoinResult> => ({ ok: false, status: 404, code: null }));
    render(<JoinLeagueForm join={join} initialCode="" />);
    fireEvent.change(screen.getByLabelText("Invite code"), { target: { value: " zz-zz zzzz " } });
    fireEvent.click(screen.getByRole("button", { name: "Join league" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invite not found"));
    expect(join).toHaveBeenCalledWith("ZZZZZZZZ");
  });

  it("says when a league is full", async () => {
    const join = vi.fn(async (): Promise<JoinResult> => ({ ok: false, status: 409, code: "FULL" }));
    render(<JoinLeagueForm join={join} initialCode="ABCDEFGH" />);
    expect(screen.getByLabelText("Invite code")).toHaveValue("ABCDEFGH");
    fireEvent.click(screen.getByRole("button", { name: "Join league" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("This league is full"));
  });

  it("shows the code, copy button and share link to the owner only", () => {
    const { rerender } = render(<LeagueInvite league={league()} origin="https://f1.test" />);
    expect(screen.getByText("ABCDEFGH")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Copy invite code" })).toBeInTheDocument();
    expect(screen.getByText("https://f1.test/fantasy/leagues?join=ABCDEFGH")).toBeInTheDocument();
    rerender(<LeagueInvite league={league({ is_owner: false, invite_code: null })} origin="https://f1.test" />);
    expect(screen.queryByRole("button", { name: "Copy invite code" })).toBeNull();
    expect(screen.queryByText("ABCDEFGH")).toBeNull();
  });
});

describe("LeagueList", () => {
  it("has an empty state", () => {
    render(<LeagueList leagues={[]} />);
    expect(screen.getByText("You are not in any leagues yet")).toBeInTheDocument();
  });
  it("links each league and marks owned ones", () => {
    render(<LeagueList leagues={[league()]} />);
    const link = screen.getByRole("link", { name: /Pit Wall/ });
    expect(link).toHaveAttribute("href", "/fantasy/leagues/11111111-1111-1111-1111-111111111111");
    expect(within(link).getByText("Owner")).toBeInTheDocument();
  });
});

describe("Leaderboard", () => {
  it("highlights the signed-in user's row", () => {
    render(<Leaderboard board={board()} />);
    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveAccessibleName(/Bravo owner \(you\)/);
    expect(rows[1]?.closest("[data-me]")).not.toBeNull();
    expect(rows[0]?.closest("[data-me]")).toBeNull();
    expect(rows[0]).not.toHaveAccessibleName(/\(you\)/);
  });
  it("shows trend arrows with accessible labels", () => {
    render(<Leaderboard board={board()} />);
    expect(screen.getByLabelText("up")).toHaveTextContent("▲");
    expect(screen.getByLabelText("down")).toHaveTextContent("▼");
    expect(screen.getByLabelText("no change")).toBeInTheDocument();
  });
  it("shows my position when I am off the page", () => {
    render(<Leaderboard board={board({ entries: [entry(1, "Alpha")], me: entry(7, "Mine") })} />);
    expect(screen.getByText("Your position")).toBeInTheDocument();
    expect(screen.getByText("Mine")).toBeInTheDocument();
  });
  it("has an empty state when nobody has scored", () => {
    render(<Leaderboard board={board({ entries: [], me: null, total_entries: 0 })} />);
    expect(screen.getByText("No scores yet")).toBeInTheDocument();
  });
});
