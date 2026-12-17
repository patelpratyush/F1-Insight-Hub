import { describe, expect, it } from "vitest";
import { formatGap, formatLapTime, formatLocalDateTime, formatRelativeTime, tagLabel } from "./format";

describe("formatLapTime", () => {
  it("formats minutes, seconds, millis", () => expect(formatLapTime(81456)).toBe("1:21.456"));
  it("pads seconds", () => expect(formatLapTime(60005)).toBe("1:00.005"));
  it("handles sub-minute", () => expect(formatLapTime(59999)).toBe("59.999"));
  it("returns dash for null", () => expect(formatLapTime(null)).toBe("—"));
});
describe("formatGap", () => {
  it("keeps lap gaps verbatim", () => expect(formatGap("+1 LAP")).toBe("+1 LAP"));
  it("dashes null", () => expect(formatGap(null)).toBe("—"));
  it("dashes empty", () => expect(formatGap("")).toBe("—"));
});
describe("formatLocalDateTime", () => {
  it("converts UTC to the given timezone", () =>
    expect(formatLocalDateTime("2025-03-16T04:00:00Z", "en-GB", "Australia/Melbourne")).toContain("15:00"));
  it("uses a different zone for the same instant", () =>
    expect(formatLocalDateTime("2025-03-16T04:00:00Z", "en-GB", "Europe/London")).toContain("04:00"));
});
describe("formatRelativeTime", () => {
  const now = new Date("2025-06-01T12:00:00Z");
  it("says just now under a minute", () => expect(formatRelativeTime("2025-06-01T11:59:30Z", now)).toBe("just now"));
  it("uses minutes", () => expect(formatRelativeTime("2025-06-01T11:45:00Z", now)).toBe("15 min ago"));
  it("uses hours", () => expect(formatRelativeTime("2025-06-01T09:00:00Z", now)).toBe("3 h ago"));
  it("uses days", () => expect(formatRelativeTime("2025-05-29T12:00:00Z", now)).toBe("3 d ago"));
  it("clamps future times", () => expect(formatRelativeTime("2025-06-01T12:05:00Z", now)).toBe("just now"));
});

describe("tagLabel", () => {
  it("title-cases snake_case refs", () => {
    expect(tagLabel("max_verstappen")).toBe("Max Verstappen");
    expect(tagLabel("red_bull")).toBe("Red Bull");
    expect(tagLabel("norris")).toBe("Norris");
  });
  it("ignores empty segments", () => expect(tagLabel("_aston__martin_")).toBe("Aston Martin"));
});
