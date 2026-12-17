import type { components } from "@f1/contract";

type Explanation = components["schemas"]["StrategyExplanation"];

export function ExplanationCard({ explanation, source }: { explanation: Explanation; source: "ai" | "fallback" }) {
  return (
    <section aria-label="Explanation" className="space-y-3 rounded-[14px] bg-carbon-800 p-5 md:p-6">
      <p className="text-[15px] text-carbon-500">{source === "ai" ? "AI-generated" : "Auto-generated summary"}</p>
      <h2 className="condensed text-[26px] font-bold leading-tight">{explanation.headline}</h2>
      {(
        [
          ["Why", explanation.reasons],
          ["Risks", explanation.risks],
        ] as const
      ).map(([title, items]) =>
        items.length > 0 ? (
          <div key={title}>
            <h3 className="text-[15px] font-semibold text-carbon-50">{title}</h3>
            <ul className="list-disc pl-5 text-[15px] text-carbon-200">
              {items.map((t, i) => (
                <li key={i}>{t}</li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
      <p className="text-[15px]">
        <span className="font-bold">Recommendation: </span>
        {explanation.recommendation}
      </p>
    </section>
  );
}
