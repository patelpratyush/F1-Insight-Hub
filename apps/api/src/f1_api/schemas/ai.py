from typing import Literal

from pydantic import BaseModel, Field

ExplanationSource = Literal["ai", "fallback"]


class StrategyExplanation(BaseModel):
    headline: str = Field(max_length=120)
    reasons: list[str] = Field(min_length=2, max_length=4)
    risks: list[str] = Field(min_length=1, max_length=3)
    recommendation: str
