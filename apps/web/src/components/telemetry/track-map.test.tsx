import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { normalizeTrack } from "@/lib/track-geometry";
import { TrackMap } from "./track-map";

const x = [0, 100, 100, 0];
const y = [0, 0, 100, 100];

function mockReducedMotion(reduce: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({
    matches: reduce && q.includes("reduce"),
    media: q,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

afterEach(() => vi.unstubAllGlobals());

describe("TrackMap", () => {
  it("places the car marker at cursorIndex", () => {
    mockReducedMotion(false);
    const { points } = normalizeTrack(x, y, 300, 16);
    render(<TrackMap x={x} y={y} colorBy="speed" values={[100, 200, 300, 250]} cursorIndex={2} />);
    const marker = screen.getByTestId("track-cursor");
    expect(Number(marker.getAttribute("cx"))).toBeCloseTo(points[2]![0]);
    expect(Number(marker.getAttribute("cy"))).toBeCloseTo(points[2]![1]);
  });

  it("hides the marker without a cursor and draws one segment per point pair plus the start line", () => {
    mockReducedMotion(false);
    const { container } = render(<TrackMap x={x} y={y} colorBy="speed" values={[1, 2, 3, 4]} cursorIndex={null} />);
    expect(screen.queryByTestId("track-cursor")).not.toBeInTheDocument();
    expect(container.querySelectorAll("[data-segment]")).toHaveLength(3);
    expect(screen.getByTestId("start-finish")).toBeInTheDocument();
  });

  it("colours segments by which driver gained time", () => {
    mockReducedMotion(false);
    // delta = time_b - time_a: rising means a gained on that segment.
    const { container } = render(
      <TrackMap x={x} y={y} colorBy="driver" values={[0, 0.1, 0.05, 0.2]} colors={["#aa0000", "#0000aa"]} />,
    );
    const strokes = [...container.querySelectorAll("[data-segment]")].map((s) => s.getAttribute("stroke"));
    expect(strokes).toEqual(["#aa0000", "#0000aa", "#aa0000"]);
  });

  it("draws itself in unless reduced motion is set", () => {
    mockReducedMotion(false);
    const { unmount } = render(<TrackMap x={x} y={y} colorBy="speed" values={[1, 2, 3, 4]} />);
    expect(screen.getByTestId("track-reveal").getAttribute("style")).toContain("track-draw");
    unmount();
    mockReducedMotion(true);
    render(<TrackMap x={x} y={y} colorBy="speed" values={[1, 2, 3, 4]} />);
    expect(screen.getByTestId("track-reveal").getAttribute("style") ?? "").not.toContain("track-draw");
  });

  it("renders extra car markers", () => {
    mockReducedMotion(true);
    render(<TrackMap x={x} y={y} colorBy="speed" cars={[{ index: 1, color: "#fff", label: "VER" }]} />);
    expect(screen.getByText("VER")).toBeInTheDocument();
  });

  it("keeps two names apart when the cars are on the same spot", () => {
    mockReducedMotion(true);
    const cars = (b: number) => [{ index: 1, color: "#fff", label: "VER" }, { index: b, color: "#0ff", label: "NOR" }];
    const height = (name: string) => Number(screen.getByText(name).getAttribute("y"));
    const { rerender } = render(<TrackMap x={x} y={y} colorBy="speed" cars={cars(1)} />);
    expect(height("NOR") - height("VER")).toBeGreaterThan(20);
    rerender(<TrackMap x={x} y={y} colorBy="speed" cars={cars(3)} />);
    expect(screen.getByText("NOR")).toBeInTheDocument();
  });

  it("renders an empty state for a track without points", () => {
    mockReducedMotion(false);
    render(<TrackMap x={[]} y={[]} colorBy="speed" />);
    expect(screen.getByText("No track position data for this lap.")).toBeInTheDocument();
  });
});
