from __future__ import annotations

import asyncio
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx


class FeedError(Exception):
    def __init__(self, provider: str, message: str):
        self.provider = provider
        super().__init__(message)


def provider_status() -> dict[str, dict[str, Any]]:
    return {
        "twelve_data": {
            "configured": bool(os.getenv("TWELVEDATA_API_KEY")),
            "purpose": "quotes and candles",
            "data_status": os.getenv("TWELVEDATA_DATA_STATUS", "delayed"),
        },
        "financial_modeling_prep": {
            "configured": bool(os.getenv("FMP_API_KEY")),
            "purpose": "economic calendar",
        },
        "finnhub": {
            "configured": bool(os.getenv("FINNHUB_API_KEY")),
            "purpose": "market news",
        },
        "fred": {
            "configured": bool(os.getenv("FRED_API_KEY")),
            "purpose": "Treasury yields",
        },
    }


async def _get_json(provider: str, url: str, params: dict[str, Any]) -> Any:
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
    except httpx.TimeoutException as exc:
        raise FeedError(provider, "The data provider request timed out.") from exc
    except httpx.HTTPStatusError as exc:
        raise FeedError(provider, f"The data provider returned HTTP {exc.response.status_code}.") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise FeedError(provider, "The data provider could not be reached or returned invalid JSON.") from exc
    if isinstance(payload, dict) and payload.get("status") == "error":
        raise FeedError(provider, str(payload.get("message", "The provider rejected the request."))[:300])
    return payload


def _feed_state(configured: bool, provider: str, message: str | None = None) -> dict[str, Any]:
    state: dict[str, Any] = {
        "status": "unavailable",
        "provider": provider,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    if message:
        state["message"] = message
    elif not configured:
        state["message"] = f"{provider} is not configured."
    return state


def _twelvedata_data_status() -> str:
    data_status = os.getenv("TWELVEDATA_DATA_STATUS", "delayed").lower()
    if data_status not in ("live", "delayed"):
        raise FeedError("Twelve Data", "TWELVEDATA_DATA_STATUS must be live or delayed.")
    return data_status


async def _fetch_quote(symbol_name: str, provider_symbol: str) -> dict[str, Any]:
    api_key = os.getenv("TWELVEDATA_API_KEY")
    if not api_key:
        return {
            "symbol": symbol_name,
            "value": None,
            **_feed_state(False, "Twelve Data"),
        }
    try:
        payload = await _get_json(
            "Twelve Data",
            "https://api.twelvedata.com/quote",
            {"symbol": provider_symbol, "apikey": api_key},
        )
        value = float(payload["close"])
        data_status = _twelvedata_data_status()
        return {
            "symbol": symbol_name,
            "provider_symbol": provider_symbol,
            "value": value,
            "change": _optional_float(payload.get("change")),
            "change_percent": _optional_float(payload.get("percent_change")),
            "timestamp": payload.get("datetime"),
            **_feed_state(True, "Twelve Data"),
            "status": data_status,
        }
    except (FeedError, KeyError, TypeError, ValueError) as exc:
        return {
            "symbol": symbol_name,
            "provider_symbol": provider_symbol,
            "value": None,
            **_feed_state(True, "Twelve Data", str(exc)),
        }


def _optional_float(value: Any) -> float | None:
    if value in (None, "", "None"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def fetch_quotes() -> dict[str, Any]:
    symbols = {
        "XAUUSD": os.getenv("TWELVEDATA_XAUUSD_SYMBOL", "XAU/USD"),
        "DXY": os.getenv("TWELVEDATA_DXY_SYMBOL", "DXY"),
        "EURUSD": os.getenv("TWELVEDATA_EURUSD_SYMBOL", "EUR/USD"),
    }
    quotes = await asyncio.gather(*(
        _fetch_quote(name, provider_symbol) for name, provider_symbol in symbols.items()
    ))
    return {
        "quotes": list(quotes),
        "data_status": next(
            (status for status in ("live", "delayed") if any(item["status"] == status for item in quotes)),
            "unavailable",
        ),
        "provider": "Twelve Data",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


async def fetch_candles(symbol: str, interval: str, outputsize: int) -> dict[str, Any]:
    api_key = os.getenv("TWELVEDATA_API_KEY")
    if not api_key:
        raise FeedError("Twelve Data", "Twelve Data is not configured.")
    data_status = _twelvedata_data_status()
    payload = await _get_json(
        "Twelve Data",
        "https://api.twelvedata.com/time_series",
        {
            "symbol": symbol,
            "interval": interval,
            "outputsize": outputsize,
            "order": "ASC",
            "apikey": api_key,
        },
    )
    values = payload.get("values")
    if not isinstance(values, list):
        raise FeedError("Twelve Data", "Twelve Data returned no candle series.")
    bars = []
    for item in values:
        try:
            bars.append({
                "timestamp": datetime.fromisoformat(item["datetime"].replace("Z", "+00:00")).isoformat(),
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
                "volume": _optional_float(item.get("volume")),
            })
        except (KeyError, TypeError, ValueError) as exc:
            raise FeedError("Twelve Data", "Twelve Data returned an invalid candle.") from exc
    return {
        "symbol": symbol,
        "interval": interval,
        "provider": "Twelve Data",
        "data_status": data_status,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "bars": bars,
    }


async def fetch_calendar(start: date | None, end: date | None) -> dict[str, Any]:
    api_key = os.getenv("FMP_API_KEY")
    if not api_key:
        return {
            "events": [],
            "provider": "Financial Modeling Prep",
            **_feed_state(False, "Financial Modeling Prep"),
        }
    start_date = start or datetime.now(timezone.utc).date()
    end_date = end or start_date + timedelta(days=14)
    if end_date < start_date:
        raise FeedError("Financial Modeling Prep", "Calendar end date must not be before start date.")
    payload = await _get_json(
        "Financial Modeling Prep",
        "https://financialmodelingprep.com/stable/economic-calendar",
        {"from": start_date.isoformat(), "to": end_date.isoformat(), "apikey": api_key},
    )
    if not isinstance(payload, list):
        raise FeedError("Financial Modeling Prep", "The calendar response was not a list.")
    if any(not isinstance(item, dict) for item in payload):
        raise FeedError("Financial Modeling Prep", "The calendar response contains an invalid event.")
    events = []
    for item in payload:
        event_name = str(item.get("event") or "")
        country = str(item.get("country") or item.get("currency") or "")
        if not event_name or country.upper() not in ("US", "USD", "UNITED STATES"):
            continue
        events.append({
            "id": f"{item.get('date', '')}:{event_name}",
            "event": event_name,
            "country": country,
            "date": item.get("date"),
            "previous": item.get("previous"),
            "forecast": item.get("estimate", item.get("forecast")),
            "actual": item.get("actual"),
            "impact": _normalize_impact(item.get("impact")),
            "source": "Financial Modeling Prep",
        })
    return {
        "events": events,
        "provider": "Financial Modeling Prep",
        "status": "live",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


async def fetch_latest_nfp() -> dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    calendar = await fetch_calendar(today - timedelta(days=120), today)
    events = calendar["events"]

    def normalized_name(event: dict[str, Any]) -> str:
        return " ".join(str(event["event"]).lower().replace("-", " ").split())

    payroll_releases = [
        event for event in events
        if "nonfarm payroll" in normalized_name(event)
        and event.get("actual") is not None
    ]
    payroll_releases.sort(key=lambda event: str(event.get("date", "")), reverse=True)
    latest = payroll_releases[0] if payroll_releases else None
    release_day = str(latest.get("date", ""))[:10] if latest else None
    release_events = [
        event for event in events
        if release_day and str(event.get("date", ""))[:10] == release_day
    ]

    def find_event(predicate):
        return next((event for event in release_events if predicate(normalized_name(event))), {})

    unemployment = find_event(lambda name: "unemployment rate" in name)
    hourly_mom = find_event(
        lambda name: "average hourly earnings" in name and ("m/m" in name or "mom" in name)
    )
    hourly_yoy = find_event(
        lambda name: "average hourly earnings" in name and ("y/y" in name or "yoy" in name)
    )
    weekly_hours = find_event(lambda name: "average weekly hours" in name)
    participation = find_event(lambda name: "labor force participation" in name or "labour force participation" in name)

    def component(event: dict[str, Any], key: str):
        return event.get(key)

    return {
        "event": "US_NFP",
        "data_status": calendar.get("status", "unavailable"),
        "provider": "Financial Modeling Prep",
        "published_at": latest.get("date") if latest else None,
        "retrieved_at": calendar.get("retrieved_at"),
        "components": {
            "payroll_actual": component(latest or {}, "actual"),
            "payroll_forecast": component(latest or {}, "forecast"),
            "payroll_previous": component(latest or {}, "previous"),
            "payroll_previous_revised": None,
            "unemployment_actual": component(unemployment, "actual"),
            "unemployment_forecast": component(unemployment, "forecast"),
            "hourly_earnings_mom_actual": component(hourly_mom, "actual"),
            "hourly_earnings_mom_forecast": component(hourly_mom, "forecast"),
            "hourly_earnings_yoy_actual": component(hourly_yoy, "actual"),
            "hourly_earnings_yoy_forecast": component(hourly_yoy, "forecast"),
            "weekly_hours_actual": component(weekly_hours, "actual"),
            "weekly_hours_forecast": component(weekly_hours, "forecast"),
            "participation_actual": component(participation, "actual"),
            "participation_forecast": component(participation, "forecast"),
        },
        "sources": [{
            "provider": "Financial Modeling Prep",
            "event": latest["event"] if latest else None,
            "date": latest["date"] if latest else None,
        }] if latest else [],
    }


def _normalize_impact(value: Any) -> str:
    impact = str(value or "").lower()
    if impact in ("high", "medium", "low"):
        return impact
    if impact.isdigit():
        return {"3": "high", "2": "medium", "1": "low"}.get(impact, "unavailable")
    return "unavailable"


async def fetch_news() -> dict[str, Any]:
    api_key = os.getenv("FINNHUB_API_KEY")
    if not api_key:
        return {
            "articles": [],
            "provider": "Finnhub",
            **_feed_state(False, "Finnhub"),
        }
    payload = await _get_json(
        "Finnhub",
        "https://finnhub.io/api/v1/news",
        {"category": "general", "token": api_key},
    )
    if not isinstance(payload, list):
        raise FeedError("Finnhub", "Finnhub returned an invalid news response.")
    articles = []
    for item in payload[:30]:
        if not isinstance(item, dict) or not item.get("headline") or not item.get("url"):
            continue
        try:
            published_at = datetime.fromtimestamp(int(item["datetime"]), timezone.utc).isoformat()
        except (KeyError, TypeError, ValueError, OSError):
            published_at = None
        articles.append({
            "headline": item["headline"],
            "summary": item.get("summary"),
            "source": item.get("source"),
            "url": item["url"],
            "published_at": published_at,
        })
    return {
        "articles": articles,
        "provider": "Finnhub",
        "status": "live",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


async def fetch_yields() -> dict[str, Any]:
    api_key = os.getenv("FRED_API_KEY")
    if not api_key:
        return {
            "indicators": [
                {"series": "US 10-year Treasury yield", "value": None, **_feed_state(False, "FRED")},
                {"series": "US 2-year Treasury yield", "value": None, **_feed_state(False, "FRED")},
            ],
            "provider": "FRED",
            "status": "unavailable",
        }

    async def latest_observation(series_id: str, label: str) -> dict[str, Any]:
        payload = await _get_json(
            "FRED",
            "https://api.stlouisfed.org/fred/series/observations",
            {
                "series_id": series_id,
                "api_key": api_key,
                "file_type": "json",
                "sort_order": "desc",
                "limit": 10,
            },
        )
        observations = payload.get("observations", [])
        valid = [item for item in observations if item.get("value") not in (None, ".")]
        if not valid:
            return {"series": label, "value": None, **_feed_state(True, "FRED", "No observation available.")}
        latest = valid[0]
        previous = valid[1] if len(valid) > 1 else None
        latest_value = float(latest["value"])
        return {
            "series": label,
            "series_id": series_id,
            "value": latest_value,
            "change": latest_value - float(previous["value"]) if previous else None,
            "previous_timestamp": previous.get("date") if previous else None,
            "timestamp": latest["date"],
            **_feed_state(True, "FRED"),
            "status": "delayed",
        }

    results = await asyncio.gather(
        latest_observation("DGS10", "US 10-year Treasury yield"),
        latest_observation("DGS2", "US 2-year Treasury yield"),
        return_exceptions=True,
    )
    indicators = []
    for label, result in zip(("US 10-year Treasury yield", "US 2-year Treasury yield"), results):
        if isinstance(result, FeedError):
            indicators.append({"series": label, "value": None, **_feed_state(True, "FRED", str(result))})
        elif isinstance(result, Exception):
            raise result
        else:
            indicators.append(result)
    return {
        "indicators": indicators,
        "provider": "FRED",
        "status": "delayed" if any(item["value"] is not None for item in indicators) else "unavailable",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
