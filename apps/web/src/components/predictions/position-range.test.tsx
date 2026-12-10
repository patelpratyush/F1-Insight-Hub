import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PositionRange } from "./position-range";

describe("PositionRange", () => {
  it("clamps the 95% interval at the grid size", () => {
    render(<PositionRange expected={19.2} ci={[17, 24]} gridSize={20} />);
    const range = screen.getByRole("img", { name: "Expected P19.2, 95% range P17 to P20" });
    const bar = range.querySelector<HTMLElement>("[data-testid=range-bar]")!;
    const left = parseFloat(bar.style.left);
    const width = parseFloat(bar.style.width);
    expect(left).toBeGreaterThanOrEqual(0);
    expect(left + width).toBeLessThanOrEqual(100);
  });
  it("clamps below P1 and renders a single-slot grid without NaN", () => {
    const { container } = render(<PositionRange expected={1} ci={[0, 1]} gridSize={1} />);
    expect(screen.getByRole("img", { name: "Expected P1.0, 95% range P1 to P1" })).toBeInTheDocument();
    expect(container.innerHTML).not.toContain("NaN");
  });
});
