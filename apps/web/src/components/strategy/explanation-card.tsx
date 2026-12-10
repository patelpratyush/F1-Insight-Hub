import type { components } from "@f1/contract";
import { Card } from "@f1/ui";

type Explanation = components["schemas"]["StrategyExplanation"];

export function ExplanationCard({ explanation, source }: { explanation: Explanation; source: "ai" | "fallback" }) {
  return (
    <Card aria-label="Explanation" className="space-y-3">
      <p className="text-xs uppercase tracking-widest text-carbon-500">{source === "ai" ? "AI-generated" : "Auto-generated summary"}</p>
      <h2 className="text-lg font-bold">{explanation.headline}</h2>
      {(
        [
          ["Why", explanation.reasons],
          ["Risks", explanation.risks],
        ] as const
      ).map(([title, items]) =>
        items.length > 0 ? (
          <div key={title}>
            <h3 className="text-sm text-carbon-500">{title}</h3>
            <ul className="list-disc pl-5 text-sm text-carbon-200">
              {items.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
      <p className="text-sm">
        <span className="font-bold">Recommendation: </span>
        {explanation.recommendation}
      </p>
    </Card>
  );
}
