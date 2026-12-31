"use client";

import { TIERS, writeChoice, type QualityChoice } from "./quality";
import { useQualityState } from "./use-quality";

const NAMES: Record<QualityChoice, string> = { auto: "Auto", low: "Low", medium: "Medium", high: "High", ultra: "Ultra" };

export function QualitySelect() {
  const { choice, settings } = useQualityState();
  return (
    <label className="flex items-center gap-2 text-sm text-carbon-200">
      3D quality
      <select
        value={choice}
        onChange={(e) => writeChoice(e.target.value as QualityChoice)}
        className="min-h-11 rounded-lg bg-carbon-700 px-3 text-[15px] text-carbon-50"
      >
        {(["auto", ...TIERS] as const).map((c) => (
          <option key={c} value={c}>{c === "auto" ? `Auto (${NAMES[settings.tier]})` : NAMES[c]}</option>
        ))}
      </select>
    </label>
  );
}
