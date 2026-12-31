import { render, screen } from "@testing-library/react";
import type { TelemetrySession } from "@f1/contract";
import { expect, it } from "vitest";
import { SessionPicker } from "./session-picker";

const session = (type: string, telemetry_status: TelemetrySession["telemetry_status"]): TelemetrySession => ({
  season: 2025, round: 17, race_name: "Azerbaijan Grand Prix", type, starts_at: "2025-09-20T12:00:00Z", telemetry_status,
});

it("tells a session that waits from one nobody has and one that went wrong", () => {
  render(<SessionPicker season={2025} seasons={[2025]} sessions={[session("R", "ready"), session("SPRINT", "waiting"), session("Q", "missing"), session("SQ", "failed")]} />);
  expect(screen.getByRole("link", { name: "Race, ready" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Sprint, temporarily unavailable" })).toBeVisible();
  expect(screen.getByLabelText("Qualifying, no lap data").tagName).toBe("SPAN");
  expect(screen.getByLabelText("Sprint Qualifying, unavailable").tagName).toBe("SPAN");
  expect(screen.getByText(/check again once a month/)).toBeVisible();
});

it("doesn't explain what isn't there", () => {
  render(<SessionPicker season={2025} seasons={[2025]} sessions={[session("R", "ready")]} />);
  expect(screen.queryByText(/once a month/)).toBeNull();
});
