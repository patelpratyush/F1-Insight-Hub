import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NewsCard, type NewsItem } from "./news-card";

const NOW = new Date("2025-06-01T12:00:00Z");
const item = (over: Partial<NewsItem> = {}): NewsItem => ({
  id: "a1",
  title: "Norris wins in Monaco",
  excerpt: "A dominant drive.",
  image_url: null,
  published_at: "2025-06-01T09:00:00Z",
  sources: [{ name: "Autosport", url: "https://example.com/a" }, { name: "RaceFans", url: "https://example.org/b" }],
  tags: { drivers: ["norris"], teams: ["red_bull"] },
  ...over,
});

describe("NewsCard", () => {
  it("links the title out with noopener noreferrer in a new tab", () => {
    render(<NewsCard item={item()} now={NOW} />);
    const link = screen.getByRole("link", { name: "Norris wins in Monaco" });
    expect(link).toHaveAttribute("href", "https://example.com/a");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("shows source names, relative time and tag chips", () => {
    render(<NewsCard item={item()} now={NOW} />);
    expect(screen.getByText(/Autosport/)).toBeInTheDocument();
    expect(screen.getByText(/RaceFans/)).toBeInTheDocument();
    expect(screen.getByText("3 h ago")).toBeInTheDocument();
    expect(screen.getByText("3 h ago").parentElement).toHaveTextContent(/^Autosport, RaceFans, 3 h ago$/);
    expect(screen.getByRole("link", { name: "Norris" })).toHaveAttribute("href", "/drivers/norris");
    expect(screen.getByRole("link", { name: "Red Bull" })).toHaveAttribute("href", "/teams/red_bull");
  });

  it("renders a hostile title and excerpt as text", () => {
    const hostile = "<img src=x onerror=alert(1)>";
    const { container } = render(<NewsCard item={item({ title: hostile, excerpt: hostile })} now={NOW} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getAllByText(hostile)).toHaveLength(2);
  });

  it("shows no publisher photo by default", () => {
    const { container } = render(<NewsCard item={item({ image_url: "https://cdn.example.com/a.jpg" })} now={NOW} />);
    expect(container.querySelector("img")).toBeNull();
  });

  it("with photos on, shows an http(s) feed image lazily and drops other schemes", () => {
    const { container, rerender } = render(<NewsCard item={item({ image_url: "https://cdn.example.com/a.jpg" })} now={NOW} photos />);
    const img = container.querySelector("img");
    expect(img).toHaveAttribute("src", "https://cdn.example.com/a.jpg");
    expect(img).toHaveAttribute("loading", "lazy");
    expect(img).toHaveAttribute("alt", "");
    rerender(<NewsCard item={item({ image_url: "javascript:alert(1)" })} now={NOW} photos />);
    expect(container.querySelector("img")).toBeNull();
  });

  it("does not link a javascript: url", () => {
    const evil = item({ title: "Click me", sources: [{ name: "Evil", url: "javascript:alert(1)" }] });
    const { container } = render(<NewsCard item={evil} now={NOW} />);
    expect(screen.getByText("Click me").closest("a")).toBeNull();
    expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  });
});
