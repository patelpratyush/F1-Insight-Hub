import { useId } from "react";
import { cn } from "@f1/ui";
import { formatPrice, type PriceItem } from "@/lib/fantasy-validate";

/** A pickable driver or constructor: a native toggle button, so it is keyboard operable. */
export function DriverCard({
  item, selected, disabled, disabledReason, onToggle,
}: {
  item: PriceItem;
  selected: boolean;
  disabled: boolean;
  disabledReason: string | null;
  onToggle: (ref: string) => void;
}) {
  const reasonId = useId();
  return (
    <button
      type="button"
      aria-pressed={selected}
      aria-label={`${item.name}, ${formatPrice(item.price)}`}
      aria-describedby={disabledReason ? reasonId : undefined}
      disabled={disabled}
      onClick={() => onToggle(item.ref)}
      className={cn(
        "flex w-full items-center justify-between rounded-md border px-3 py-2 text-left text-sm transition-colors",
        selected ? "border-team bg-carbon-800 text-white" : "border-carbon-700 text-carbon-200 hover:bg-carbon-800",
        "disabled:cursor-not-allowed disabled:opacity-50",
      )}
    >
      <span>{item.name}</span>
      <span className="tabular-nums">{formatPrice(item.price)}</span>
      {disabledReason ? (
        <span id={reasonId} className="sr-only">
          {disabledReason}
        </span>
      ) : null}
    </button>
  );
}
