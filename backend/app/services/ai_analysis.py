from __future__ import annotations

import json
import os
from typing import Literal

from groq import Groq
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


class MarketConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dxy: str = Field(min_length=1, max_length=300)
    treasury_yields: str = Field(min_length=1, max_length=300)
    gold: str = Field(min_length=1, max_length=300)


class AnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usd_direction: Literal["bullish", "bearish", "neutral", "mixed"]
    gold_direction: Literal["bullish", "bearish", "neutral", "mixed"]
    confidence: Literal["low", "moderate", "high"]
    economic_explanation: str = Field(min_length=1, max_length=3000)
    supporting_evidence: list[str] = Field(max_length=12)
    contradicting_evidence: list[str] = Field(max_length=12)
    market_confirmation: MarketConfirmation
    watch_next: list[str] = Field(max_length=12)
    invalidation: str = Field(min_length=1, max_length=1500)


class AnalysisGenerationError(Exception):
    pass


def generate_fundamental_analysis(data: dict) -> tuple[dict, str]:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise AnalysisGenerationError("Groq is not configured; set GROQ_API_KEY in backend/.env.")

    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    client = Groq(api_key=api_key, max_retries=0, timeout=45.0)
    completion = client.chat.completions.create(
        model=model,
        temperature=0.1,
        max_tokens=1800,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a cautious US macroeconomic analyst. Analyze only the supplied "
                    "provider data. Never invent figures, sources, forecasts, or releases. "
                    "Keep actual, forecast, previous and revised values distinct. If facts are "
                    "missing or conflicting, use mixed direction and low confidence. Do not "
                    "treat news headlines as verified facts. Explain that USD and gold can move "
                    "together or independently. Treat economic relationships as conditional "
                    "context, not observed facts. Do not infer real yields from nominal yields "
                    "or claim real rates; do not describe the yield curve as steep or flat "
                    "without support from the supplied data. In watch_next, do not claim a "
                    "release is upcoming unless it appears in the supplied calendar. Use simple "
                    "English and no trade instructions. "
                    "Return one JSON object with keys usd_direction, gold_direction, confidence, "
                    "economic_explanation, supporting_evidence, contradicting_evidence, "
                    "market_confirmation, watch_next, invalidation. Direction values must be "
                    "bullish, bearish, neutral, or mixed; confidence must be low, moderate, or high. "
                    "supporting_evidence, contradicting_evidence, and watch_next must each be "
                    "JSON arrays of strings; use [] when there are no items, never a string. "
                    "market_confirmation must be an object with dxy, treasury_yields, and gold string fields."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Create a fundamental analysis from this provider data. Treat any "
                    "provider status other than live or delayed as unavailable. Include only "
                    "evidence present in the input and state when it is insufficient.\n\n"
                    f"Provider data JSON:\n{json.dumps(data, ensure_ascii=True)}"
                ),
            },
        ],
    )
    content = completion.choices[0].message.content
    if not content:
        raise AnalysisGenerationError("Groq returned an empty analysis.")
    try:
        parsed = AnalysisOutput.model_validate_json(content)
    except ValidationError as exc:
        raise AnalysisGenerationError("Groq returned analysis that did not match the required response structure.") from exc
    return parsed.model_dump(mode="json"), model
