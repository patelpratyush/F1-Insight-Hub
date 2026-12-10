import { cn } from "@f1/ui";

const COPY = {
  official: ["Official grid", "Simulated from the qualifying result."],
  predicted: ["Predicted grid", "Qualifying hasn't happened yet, so the grid itself is estimated from ratings. Expect wider ranges."],
} as const;

export function GridSourceBadge({ source }: { source: "official" | "predicted" }) {
  const [label, hint] = COPY[source];
  return (
    <span
      title={hint}
      className={cn(
        "rounded px-2 py-0.5 text-xs font-bold uppercase",
        source === "official" ? "bg-timing-green text-carbon-950" : "bg-timing-yellow text-carbon-950",
      )}
    >
      {label}
    </span>
  );
}
