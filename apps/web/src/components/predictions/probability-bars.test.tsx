import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { formatPct, ProbabilityBar } from "./probability-bars";

describe("formatPct", () => {
  it("renders one decimal", () => {
    expect(formatPct(0.25)).toBe("25.0%");
    expect(formatPct(0.1234)).toBe("12.3%");
  });
  it("handles 0, 1 and bad input without NaN", () => {
    expect(formatPct(0)).toBe("0.0%");
    expect(formatPct(1)).toBe("100.0%");
    expect(formatPct(Number.NaN)).toBe("0.0%");
    expect(formatPct(1.2)).toBe("100.0%");
  });
});

describe("ProbabilityBar", () => {
  it.each([[0, "1%"], [1, "100%"]])("renders %s without NaN and a valid bar width", (v, width) => {
    const { container } = render(<ProbabilityBar value={v} />);
    expect(container.textContent).not.toContain("NaN");
    const bar = container.querySelector<HTMLElement>("[data-testid=prob-fill]");
    expect(bar?.style.width).toBe(width); // barWidth keeps a 1% sliver so empty bars still read as a track
  });
});
