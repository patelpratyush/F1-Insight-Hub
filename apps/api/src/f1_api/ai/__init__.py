"""AI-written strategy explanations (Claude), off unless ANTHROPIC_API_KEY is set."""

from f1_api.ai.claude import Explainer, build_prompt, make_explainer

__all__ = ["Explainer", "build_prompt", "make_explainer"]
