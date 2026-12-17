import { barWidth } from "@/lib/home";

/** Probability (0..1) to a 0..1 value safe for display; NaN and out-of-range inputs clamp. */
const clamp01 = (p: number) => (Number.isFinite(p) ? Math.min(1, Math.max(0, p)) : 0);

export const formatPct = (p: number): string => `${(clamp01(p) * 100).toFixed(1)}%`;

/** A percentage with a thin bar under it; the text carries the meaning, the bar is decoration. */
export function ProbabilityBar({ value }: { value: number }) {
  const p = clamp01(value);
  return (
    <span className="inline-flex min-w-16 flex-col items-end gap-1">
      <span className="condensed text-lg leading-none">{formatPct(p)}</span>
      <span aria-hidden className="h-1.5 w-full rounded-full bg-carbon-950">
        <span data-testid="prob-fill" className="block h-1.5 rounded-full bg-team" style={{ width: barWidth(p, 1) }} />
      </span>
    </span>
  );
}
