import { cn } from "@f1/ui";
import { formatPrice } from "@/lib/fantasy-validate";

/** Remaining budget; red when over. Changes are announced politely to screen readers. */
export function BudgetMeter({ spent, budget }: { spent: number; budget: number }) {
  const left = budget - spent;
  const over = left < 0;
  const pct = Math.min(100, Math.max(0, (spent / budget) * 100));
  return (
    <div className="space-y-1">
      <div aria-live="polite" className={cn("text-sm tabular-nums", over ? "text-brand" : "text-carbon-50")}>
        {formatPrice(left)} left
      </div>
      <div className="h-1.5 rounded bg-carbon-800" aria-hidden>
        <div className={cn("h-full rounded", over ? "bg-brand" : "bg-timing-green")} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
