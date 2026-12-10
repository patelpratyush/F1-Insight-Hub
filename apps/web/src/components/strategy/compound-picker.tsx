import { cn, compoundClass } from "@f1/ui";
import { COMPOUNDS, type Compound } from "@/lib/strategy-form";

const LABEL: Record<Compound, string> = { SOFT: "Soft", MEDIUM: "Medium", HARD: "Hard", INTERMEDIATE: "Intermediate", WET: "Wet" };

export function CompoundPicker({ label, value, onChange }: { label: string; value: Compound; onChange: (c: Compound) => void }) {
  return (
    <span className="flex items-center gap-2 text-sm">
      <span aria-hidden className={cn("h-3 w-3 rounded-full", compoundClass[value])} />
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value as Compound)}
        className="rounded border border-carbon-700 bg-carbon-800 px-2 py-1"
      >
        {COMPOUNDS.map((c) => (
          <option key={c} value={c}>
            {LABEL[c]}
          </option>
        ))}
      </select>
    </span>
  );
}
