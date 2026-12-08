from __future__ import annotations

import json
import os
from typing import Any, Literal

import httpx
from groq import Groq, GroqError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


def _normalize_text_items(value: Any) -> Any:
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        return value
    normalized = []
    for item in value:
        if isinstance(item, str):
            normalized.append(item)
            continue
        if not isinstance(item, dict):
            raise ValueError("Evidence items must be strings or source-backed fact objects.")
        label = next(
            (str(item[key]).strip() for key in ("fact", "text", "headline", "indicator", "event")
             if item.get(key) not in (None, "")),
            None,
        )
        value_text = item.get("value")
        unit = item.get("unit")
        if label and value_text is not None:
            label = f"{label}: {value_text}{f' {unit}' if unit else ''}"
        details = [
            str(item[key]).strip()
            for key in ("reference_period", "provider", "status")
            if item.get(key) not in (None, "")
        ]
        if not label:
            raise ValueError("Fact objects must include a recognizable factual field.")
        normalized.append("; ".join([label, *details]))
    return normalized


class MarketConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dxy: Literal["confirmed", "not_confirmed", "unavailable"]
    us_2y_yield: Literal["confirmed", "not_confirmed", "unavailable"]
    us_10y_yield: Literal["confirmed", "not_confirmed", "unavailable"]
    gold: Literal["confirmed", "not_confirmed", "unavailable"]


class BiasAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: Literal["bullish", "bearish", "neutral", "mixed"]
    confidence: Literal["low", "moderate", "high"]
    time_horizon: Literal["immediate", "intraday", "short_term", "medium_term"]
    supporting_evidence: list[str] = Field(max_length=12)
    contradicting_evidence: list[str] = Field(max_length=12)
    confirmation_conditions: list[str] = Field(max_length=12)
    invalidation_conditions: list[str] = Field(max_length=12)

    @field_validator(
        "supporting_evidence",
        "contradicting_evidence",
        "confirmation_conditions",
        "invalidation_conditions",
        mode="before",
    )
    @classmethod
    def normalize_lists(cls, value: Any) -> Any:
        return _normalize_text_items(value)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(min_length=1, max_length=200)
    conditions: str = Field(min_length=1, max_length=500)
    usd_direction: Literal["bullish", "bearish", "neutral", "mixed"]
    gold_direction: Literal["bullish", "bearish", "neutral", "mixed"]
    implications: str = Field(min_length=1, max_length=500)

    @field_validator("conditions", "implications", mode="before")
    @classmethod
    def normalize_descriptions(cls, value: Any) -> Any:
        if isinstance(value, list):
            return "; ".join(_normalize_text_items(value))
        return value

    @field_validator("usd_direction", "gold_direction", mode="before")
    @classmethod
    def normalize_directions(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        normalized = value.casefold()
        directions = {
            direction for direction in ("bullish", "bearish", "neutral", "mixed")
            if direction in normalized
        }
        if any(
            f"{negation} {direction}" in normalized
            for negation in ("no", "not", "non")
            for direction in directions
        ):
            return "mixed"
        if "mixed" in directions or len(directions) > 1:
            return "mixed"
        if len(directions) == 1:
            return next(iter(directions))
        return value


class AnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=3000)
    confirmed_facts: list[str] = Field(max_length=12)
    unconfirmed_claims: list[str] = Field(max_length=12)
    what_changed: list[str] = Field(max_length=12)
    economic_implications: list[str] = Field(max_length=12)
    market_priced_in: str = Field(min_length=1, max_length=1500)
    usd_bias: BiasAssessment
    gold_bias: BiasAssessment
    market_confirmation: MarketConfirmation
    scenarios: list[Scenario] = Field(max_length=3)
    next_things_to_watch: list[str] = Field(max_length=12)

    @field_validator(
        "confirmed_facts",
        "unconfirmed_claims",
        "what_changed",
        "economic_implications",
        "next_things_to_watch",
        mode="before",
    )
    @classmethod
    def normalize_lists(cls, value: Any) -> Any:
        return _normalize_text_items(value)

    @field_validator("market_priced_in", mode="before")
    @classmethod
    def normalize_market_priced_in(cls, value: Any) -> Any:
        if isinstance(value, list):
            normalized = _normalize_text_items(value)
            return "; ".join(normalized) if normalized else (
                "Insufficient evidence to assess what is priced in."
            )
        return value


class AnalysisGenerationError(Exception):
    pass


def _analysis_messages(data: dict) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "You are a cautious US macroeconomic analyst. Analyze only the supplied "
                "provider data. Never invent figures, sources, forecasts, or releases. "
                "Keep actual, forecast, previous and revised values distinct. Put only "
                "facts from official publishers in confirmed_facts. Keep secondary headlines "
                "and user-supplied event names in unconfirmed_claims unless independently "
                "verified by supplied official data. If evidence is missing or conflicting, "
                "lower confidence and use mixed direction where appropriate. USD and gold "
                "can move together or independently. Treat economic relationships as "
                "conditional context, not observed facts. Do not infer real yields from "
                "nominal yields or claim real rates; do not describe the yield curve as steep "
                "or flat without supplied data. Do not claim a release is upcoming unless it "
                "appears in the supplied calendar. Scenarios are conditional possibilities, "
                "not predictions or trade instructions. Use simple English. "
                "Return one JSON object with exactly these keys: summary, confirmed_facts, "
                "unconfirmed_claims, what_changed, economic_implications, market_priced_in, "
                "usd_bias, gold_bias, market_confirmation, scenarios, next_things_to_watch. "
                "Each bias must have direction, confidence, time_horizon, supporting_evidence, "
                "contradicting_evidence, confirmation_conditions, invalidation_conditions. "
                "Directions: bullish, bearish, neutral, mixed. Confidence: low, moderate, high. "
                "Horizons: immediate, intraday, short_term, medium_term. Each scenario must "
                "have scenario, conditions, usd_direction, gold_direction, implications. "
                "Every bias and scenario direction must be exactly bullish, bearish, neutral, or mixed. "
                "Market confirmation must have dxy, us_2y_yield, us_10y_yield, gold; each "
                "value must be confirmed, not_confirmed, or unavailable. Evidence and watch "
                "fields must be JSON arrays of strings; scenarios must be an array of objects. "
                "Scenario conditions and implications may be strings or arrays of strings. "
                "Use [] when an array has no items, never a string for an array. "
                "Evidence arrays must contain plain strings, not copied provider-record "
                "objects; summarize a source fact as one string with its observation period. "
                "Each facts, claims, changes, implications, evidence, condition, and watch "
                "array must contain at most 12 items; scenarios must contain at most 3. "
                "Prioritize the most relevant items. "
                "market_priced_in must be one string, never an array; if unavailable, write "
                "'Insufficient evidence to assess what is priced in.'"
            ),
        },
        {
            "role": "user",
            "content": (
                "Create a fundamental analysis from this provider data. Treat unavailable "
                "data as no evidence. Treat stale observations as historical, not current, "
                "and state that clearly. Assess USD and gold separately. Do not claim the "
                "market has priced in a fact without supplied evidence. State when the "
                "evidence is insufficient; use empty arrays rather than invented evidence. "
                "Do not invent event IDs, timestamps, citations or URLs.\n\n"
                f"Provider data JSON:\n{json.dumps(data, ensure_ascii=True)}"
            ),
        },
    ]


def _normalize_analysis(parsed: AnalysisOutput) -> dict[str, Any]:
    result = parsed.model_dump(mode="json")
    usd_bias = result["usd_bias"]
    gold_bias = result["gold_bias"]
    confidence_rank = {"low": 0, "moderate": 1, "high": 2}
    global_confidence = min(
        (usd_bias["confidence"], gold_bias["confidence"]),
        key=lambda value: confidence_rank[value],
    )
    evidence = list(dict.fromkeys(
        usd_bias["supporting_evidence"] + gold_bias["supporting_evidence"]
    ))[:12]
    contradictions = list(dict.fromkeys(
        usd_bias["contradicting_evidence"] + gold_bias["contradicting_evidence"]
    ))[:12]
    confirmations = result["market_confirmation"]
    yield_states = (confirmations["us_2y_yield"], confirmations["us_10y_yield"])
    legacy_yields = (
        "confirmed" if all(state == "confirmed" for state in yield_states)
        else "unavailable" if all(state == "unavailable" for state in yield_states)
        else "not_confirmed"
    )
    invalidation_conditions = list(dict.fromkeys(
        usd_bias["invalidation_conditions"] + gold_bias["invalidation_conditions"]
    ))
    result.update({
        "usd_direction": usd_bias["direction"],
        "gold_direction": gold_bias["direction"],
        "confidence": global_confidence,
        "economic_explanation": result["summary"],
        "supporting_evidence": evidence,
        "contradicting_evidence": contradictions,
        "market_confirmation": {**confirmations, "treasury_yields": legacy_yields},
        "watch_next": result["next_things_to_watch"],
        "invalidation": " ".join(invalidation_conditions) or "No specific invalidation condition was provided.",
    })
    return result


def _parse_analysis(content: str | None, provider: str) -> dict[str, Any]:
    if not content:
        raise AnalysisGenerationError(f"{provider} returned an empty analysis.")
    try:
        parsed = AnalysisOutput.model_validate_json(content)
    except ValidationError as exc:
        fields = ", ".join(
            f"{'.'.join(str(part) for part in error['loc'])} ({error['type']})"
            for error in exc.errors(include_input=False)
        )
        raise AnalysisGenerationError(
            f"{provider} returned analysis that did not match the required response structure"
            + (f": {fields}" if fields else ".")
        ) from exc
    return _normalize_analysis(parsed)


def _compact_ollama_data(data: dict[str, Any]) -> dict[str, Any]:
    compact = dict(data)
    list_limits = {
        "market_quotes": 3,
        "treasury_yields": 4,
        "calendar_events": 8,
        "official_economic_data": 12,
        "fomc_meetings": 4,
    }
    for key, limit in list_limits.items():
        items = data.get(key)
        if isinstance(items, list):
            compact[key] = items[:limit]

    news = data.get("market_news")
    if isinstance(news, list):
        compact["market_news"] = [
            {
                key: item.get(key)
                for key in ("headline", "source", "published_at", "source_type", "verification_status")
                if item.get(key) is not None
            }
            for item in news[:4]
            if isinstance(item, dict)
        ]

    developments = data.get("event_developments")
    if isinstance(developments, list):
        compact["event_developments"] = [
            {
                **{
                    key: item.get(key)
                    for key in (
                        "id", "title", "category", "importance", "status",
                        "material_revision", "material_update",
                    )
                    if item.get(key) is not None
                },
                **(
                    {"latest_summary": item["latest_summary"][:240]}
                    if isinstance(item.get("latest_summary"), str)
                    else {}
                ),
            }
            for item in developments[:4]
            if isinstance(item, dict)
        ]
    return compact


def _request_ollama(data: dict, base_url: str, model: str) -> str:
    messages = _analysis_messages(_compact_ollama_data(data))
    messages[0]["content"] += (
        " Keep this local fallback concise: include at most 8 confirmed facts, 4 claims, "
        "4 changes, 4 implications, 4 items in each evidence/condition array, 2 scenarios, "
        "and 5 watch items. Keep each item brief and prioritize the most important facts."
    )
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/chat",
        json={
            "model": model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": 1800, "num_ctx": 4096},
        },
        timeout=httpx.Timeout(240.0, connect=5.0),
    )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise AnalysisGenerationError("Ollama returned an invalid response.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("message"), dict):
        raise AnalysisGenerationError("Ollama returned an invalid response.")
    content = payload["message"].get("content")
    if not isinstance(content, str):
        raise AnalysisGenerationError("Ollama returned an invalid response.")
    return content


def _groq_failure(exc: Exception) -> str:
    if isinstance(exc, GroqError):
        status_code = getattr(exc, "status_code", None)
        return f"{type(exc).__name__}, HTTP {status_code}" if status_code else type(exc).__name__
    return str(exc)


def _ollama_failure(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, httpx.RequestError):
        return type(exc).__name__
    if isinstance(exc, httpx.InvalidURL):
        return "invalid OLLAMA_BASE_URL"
    return str(exc)


def generate_fundamental_analysis(data: dict) -> tuple[dict, str]:
    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    primary_error = "Groq is not configured."

    if api_key:
        try:
            client = Groq(api_key=api_key, max_retries=0, timeout=45.0)
            completion = client.chat.completions.create(
                model=model,
                temperature=0.1,
                max_tokens=3600,
                response_format={"type": "json_object"},
                messages=_analysis_messages(data),
            )
            content = completion.choices[0].message.content
            return _parse_analysis(content, "Groq"), model
        except (GroqError, AnalysisGenerationError) as exc:
            primary_error = _groq_failure(exc)

    ollama_model = os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    ollama_base_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
    try:
        content = _request_ollama(data, ollama_base_url, ollama_model)
        return _parse_analysis(content, "Ollama"), f"ollama/{ollama_model}"
    except (AnalysisGenerationError, httpx.HTTPError, httpx.InvalidURL) as exc:
        fallback_error = _ollama_failure(exc)
        raise AnalysisGenerationError(
            f"Groq analysis failed ({primary_error}); Ollama fallback failed ({fallback_error}). "
            f"Ensure Ollama is running at OLLAMA_BASE_URL and model '{ollama_model}' is installed."
        ) from exc
