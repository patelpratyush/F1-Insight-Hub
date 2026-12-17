import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TeamTheme } from "./team-theme";

describe("TeamTheme", () => {
  it("sets --team and the --color-team that bg-team reads", () => {
    const { container } = render(<TeamTheme color="#FF8000"><span>x</span></TeamTheme>);
    const style = (container.firstChild as HTMLElement).style;
    expect(style.getPropertyValue("--team")).toBe("#FF8000");
    expect(style.getPropertyValue("--color-team")).toBe("#FF8000");
  });
});
