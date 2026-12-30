"""Strategy explanations written by Claude, with a deterministic fallback for every failure."""

import asyncio
import hashlib
import json
from typing import Any

import structlog
from f1_core.strategy import StrategyComparison
from pydantic import BaseModel
from redis.asyncio import Redis

from f1_api.ai import budget, fallback
from f1_api.config import Settings
from f1_api.schemas.ai import ExplanationSource, StrategyExplanation

log = structlog.get_logger()

TIMEOUT_S = 10.0
CACHE_TTL_S = 7 * 86400
SYSTEM = (
    "You explain Formula 1 tyre strategy simulation results to fans. Use only the numbers "
    "given. Refer to strategies by their labels. If a strategy is too close to the fastest to "
    "call, say they are level and name no winner between them. Headline at most 120 characters; "
    "2 to 4 reasons; 1 to 3 risks; one recommendation sentence."
)


def build_prompt(comparison: list[StrategyComparison], context: dict[str, Any]) -> str:
    """Only numbers and compound names: user-entered text (e.g. strategy names) never enters
    the prompt, so it cannot inject instructions."""
    data = {
        "race": {
            "total_laps": int(context["total_laps"]),
            "wet": bool(context["wet"]),
            "pit_loss_s": float(context["pit_loss_s"]),
            "safety_car_probability": float(context["safety_car_probability"]),
        },
        "results_fastest_first": [
            {
                "label": fallback.label(c),
                "stints": [
                    {"compound": str(s["compound"]), "laps": int(s["laps"])}
                    for s in fallback.strategy_stints(context, c)
                ],
                "mean_time_s": round(c.mean_time_s, 1),
                "p10_s": round(c.p10_s, 1),
                "p90_s": round(c.p90_s, 1),
                "delta_to_best_s": round(c.delta_to_best_s, 1),
                "share_of_simulations_fastest": round(c.win_prob_vs_best, 3),
                "too_close_to_the_fastest_to_call": c.equivalent_to_best,
            }
            for c in comparison
        ],
    }
    return "Explain these strategy simulation results:\n" + json.dumps(data, sort_keys=True)


class Explainer:
    def __init__(
        self,
        redis: Redis,
        client: Any,  # AsyncAnthropic, a test fake with .messages.parse, or None (AI off)
        *,
        model: str,
        daily_budget: int,
        timeout_s: float = TIMEOUT_S,
    ) -> None:
        self.redis, self.client, self.model = redis, client, model
        self.daily_budget, self.timeout_s = daily_budget, timeout_s

    async def explain(
        self, comparison: list[StrategyComparison], context: dict[str, Any]
    ) -> tuple[StrategyExplanation, ExplanationSource]:
        if self.client is None or len(comparison) < 2:  # one plan needs no analysis
            return fallback.explain(comparison, context), "fallback"
        prompt = build_prompt(comparison, context)
        key = "ai:expl:" + hashlib.sha256((prompt + self.model).encode()).hexdigest()
        try:
            if cached := await self.redis.get(key):
                return StrategyExplanation.model_validate_json(cached), "ai"
            # Cache hits are free; only real calls count against the daily budget.
            if not await budget.take(self.redis, self.daily_budget):
                return fallback.explain(comparison, context), "fallback"
            response = await asyncio.wait_for(
                self.client.messages.parse(
                    model=self.model,
                    max_tokens=2000,
                    system=SYSTEM,
                    messages=[{"role": "user", "content": prompt}],
                    output_format=StrategyExplanation,
                    output_config={"effort": "low"},
                ),
                self.timeout_s,
            )
            out = response.parsed_output  # None on a refusal
            if isinstance(out, BaseModel):
                out = out.model_dump()
            explanation = StrategyExplanation.model_validate(out)
            await self.redis.set(key, explanation.model_dump_json(), ex=CACHE_TTL_S)
            return explanation, "ai"
        except Exception as exc:  # timeout, API error, invalid output: never fail the request
            log.warning("ai_explanation_fallback", error=type(exc).__name__)
            return fallback.explain(comparison, context), "fallback"


def make_explainer(settings: Settings, redis: Redis) -> Explainer:
    """No key (the default) = deterministic summaries only; nothing ever calls out."""
    client = None
    if settings.anthropic_api_key:
        from anthropic import AsyncAnthropic  # over half the api's start-up time: only with a key

        client = AsyncAnthropic(api_key=settings.anthropic_api_key, max_retries=0)
    return Explainer(
        redis, client, model=settings.ai_model, daily_budget=settings.ai_daily_budget_calls
    )
