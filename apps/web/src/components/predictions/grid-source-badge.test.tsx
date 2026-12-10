import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GridSourceBadge } from "./grid-source-badge";

describe("GridSourceBadge", () => {
  it("labels the grid source", () => {
    const { rerender } = render(<GridSourceBadge source="official" />);
    expect(screen.getByText("Official grid")).toBeInTheDocument();
    rerender(<GridSourceBadge source="predicted" />);
    expect(screen.getByText("Predicted grid")).toBeInTheDocument();
  });
});
