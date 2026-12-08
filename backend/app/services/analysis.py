from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, HttpUrl, model_validator

Bias = Literal["bullish", "bearish", "neutral", "mixed"]
Confidence = Literal["low", "moderate", "high"]
EvidenceDirection = Literal["usd_bullish", "usd_bearish", "neutral"]


class NfpAnalysisInput(BaseModel):
    payroll_actual: float | None = None
    payroll_forecast: float | None = None
    payroll_previous: float | None = None
    payroll_previous_revised: float | None = None
    unemployment_actual: float | None = None
    unemployment_forecast: float | None = None
    hourly_earnings_mom_actual: float | None = None
    hourly_earnings_mom_forecast: float | None = None
    hourly_earnings_yoy_actual: float | None = None
    hourly_earnings_yoy_forecast: float | None = None
    weekly_hours_actual: float | None = None
    weekly_hours_forecast: float | None = None
    participation_actual: float | None = None
    participation_forecast: float | None = None
    source_name: str | None = Field(default=None, max_length=120)
    source_url: HttpUrl | None = None
    published_at: datetime | None = None
    data_status: Literal["user_supplied", "demo", "delayed"] = "user_supplied"


class Evidence(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=500)
    direction: EvidenceDirection
    source_url: HttpUrl | None = None
    observed_at: datetime | None = None


class FundamentalAnalysisInput(BaseModel):
    event: str = Field(min_length=1, max_length=120)
    evidence: list[Evidence] = Field(min_length=1, max_length=30)


class OHLCBar(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_ohlc_range(self):
        if self.high < self.low:
            raise ValueError("high must be greater than or equal to low")
        if not self.low <= self.open <= self.high or not self.low <= self.close <= self.high:
            raise ValueError("open and close must be within the low/high range")
        return self


class TechnicalAnalysisInput(BaseModel):
    instrument: str = Field(min_length=1, max_length=20)
    timeframe: str = Field(min_length=1, max_length=10)
    bars: list[OHLCBar] = Field(min_length=2, max_length=5000)
    source_name: str | None = Field(default=None, max_length=120)


def _surprise(actual: float | None, expected: float | None) -> float | None:
    if actual is None or expected is None:
        return None
    return round(actual - expected, 8)


def _surprise_percent(actual: float | None, expected: float | None) -> float | None:
    if actual is None or expected in (None, 0):
        return None
    return round((actual - expected) / abs(expected) * 100, 8)


def _score_assessment(event: str, evidence: list[Evidence], data_status: str) -> dict:
    bullish = [item for item in evidence if item.direction == "usd_bullish"]
    bearish = [item for item in evidence if item.direction == "usd_bearish"]
    available = len(bullish) + len(bearish)

    if available < 2 or (bullish and bearish):
        usd_bias: Bias = "mixed"
    elif bullish:
        usd_bias = "bullish"
    elif bearish:
        usd_bias = "bearish"
    else:
        usd_bias = "neutral"

    confidence: Confidence = "low"
    if available >= 3 and not (bullish and bearish):
        confidence = "moderate"

    bias_direction = {"bullish": "usd_bullish", "bearish": "usd_bearish"}.get(usd_bias)
    opposing_direction = {"usd_bullish": "usd_bearish", "usd_bearish": "usd_bullish"}.get(bias_direction)
    return {
        "id": str(uuid4()),
        "event": event,
        "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
        "data_status": data_status,
        "usd_bias": usd_bias,
        "xauusd_bias": "mixed",
        "conditional_xauusd_implication": (
            "bearish_if_usd_strength_is_confirmed" if usd_bias == "bullish"
            else "bullish_if_usd_weakness_is_confirmed" if usd_bias == "bearish"
            else "mixed_or_unavailable_until_market_confirmation"
        ),
        "confidence": confidence,
        "summary": (
            "Evidence conflicts or is insufficient; market direction is mixed."
            if usd_bias == "mixed"
            else "Directional assessment is conditional and requires confirmation from live market data."
        ),
        "supporting_evidence": [
            item.model_dump(mode="json") for item in evidence
            if item.direction in (bias_direction, "usd_bullish", "usd_bearish") and item.direction != "neutral"
            and (usd_bias == "mixed" or item.direction == bias_direction)
        ],
        "contradicting_evidence": [
            item.model_dump(mode="json") for item in evidence
            if opposing_direction is not None and item.direction == opposing_direction
        ],
        "market_confirmation": {"dxy": "unavailable", "us_two_year_yield": "unavailable", "gold": "unavailable"},
        "bullish_gold_scenario": ["Gold may strengthen if USD and yields weaken and price confirms."],
        "bearish_gold_scenario": ["Gold may weaken if USD and yields strengthen and price confirms."],
        "invalidation_conditions": ["Reassess if market reaction contradicts the supplied evidence."],
        "sources": [
            {"url": str(item.source_url), "observed_at": item.observed_at.isoformat() if item.observed_at else None}
            for item in evidence if item.source_url
        ],
    }


def analyse_nfp(data: NfpAnalysisInput) -> dict:
    evidence: list[Evidence] = []
    metrics = [
        ("payrolls", data.payroll_actual, data.payroll_forecast, 1),
        ("hourly_earnings_mom", data.hourly_earnings_mom_actual, data.hourly_earnings_mom_forecast, 1),
        ("hourly_earnings_yoy", data.hourly_earnings_yoy_actual, data.hourly_earnings_yoy_forecast, 1),
        ("unemployment", data.unemployment_actual, data.unemployment_forecast, -1),
        ("average_weekly_hours", data.weekly_hours_actual, data.weekly_hours_forecast, 1),
        ("labour_force_participation", data.participation_actual, data.participation_forecast, 1),
    ]
    for category, actual, forecast, usd_sign in metrics:
        surprise = _surprise(actual, forecast)
        if surprise is None or surprise == 0:
            continue
        direction: EvidenceDirection = "usd_bullish" if surprise * usd_sign > 0 else "usd_bearish"
        evidence.append(Evidence(
            category=category,
            description=f"{category}: actual {actual:g}, forecast {forecast:g}, surprise {surprise:+g}.",
            direction=direction,
            source_url=data.source_url,
            observed_at=data.published_at,
        ))

    previous_for_revision = data.payroll_previous
    if data.payroll_previous_revised is not None and previous_for_revision is not None:
        revision = _surprise(data.payroll_previous_revised, previous_for_revision)
        if revision:
            evidence.append(Evidence(
                category="payroll_revision",
                description=f"Previous payrolls revised by {revision:+g}.",
                direction="usd_bullish" if revision > 0 else "usd_bearish",
                source_url=data.source_url,
                observed_at=data.published_at,
            ))

    result = _score_assessment("US_NFP", evidence, data.data_status)
    result["surprises"] = {
        "payrolls": _surprise(data.payroll_actual, data.payroll_forecast),
        "payrolls_percent": _surprise_percent(data.payroll_actual, data.payroll_forecast),
        "payrolls_vs_previous": _surprise(data.payroll_actual, data.payroll_previous),
        "payrolls_vs_revised_previous": _surprise(data.payroll_actual, data.payroll_previous_revised),
        "unemployment": _surprise(data.unemployment_actual, data.unemployment_forecast),
        "hourly_earnings_mom": _surprise(data.hourly_earnings_mom_actual, data.hourly_earnings_mom_forecast),
        "hourly_earnings_yoy": _surprise(data.hourly_earnings_yoy_actual, data.hourly_earnings_yoy_forecast),
        "payroll_revision": (
            _surprise(data.payroll_previous_revised, data.payroll_previous)
            if data.payroll_previous_revised is not None and data.payroll_previous is not None else None
        ),
    }
    result["data_quality"] = {
        "inputs_available": sum(actual is not None for _, actual, _, _ in metrics),
        "market_reaction_checked": False,
        "note": "User-supplied values are not independently verified. An actual value of zero is preserved as zero; missing values remain null.",
    }
    result["source"] = {
        "name": data.source_name,
        "url": str(data.source_url) if data.source_url else None,
        "published_at": data.published_at.isoformat() if data.published_at else None,
        "retrieved_at": result["analysis_timestamp"],
    }
    return result
