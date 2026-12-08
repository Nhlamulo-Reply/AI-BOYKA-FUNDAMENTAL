from __future__ import annotations

import asyncio
import copy
import html
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin

import httpx


class FeedError(Exception):
    def __init__(self, provider: str, message: str):
        self.provider = provider
        super().__init__(message)


BLS_SERIES = {
    "CUSR0000SA0": {
        "indicator": "CPI, all items",
        "unit": "Index, 1982-84=100",
        "frequency": "monthly",
        "seasonal_adjustment": "seasonally adjusted",
        "source_url": "https://data.bls.gov/timeseries/CUSR0000SA0",
    },
    "CUSR0000SA0L1E": {
        "indicator": "Core CPI, less food and energy",
        "unit": "Index, 1982-84=100",
        "frequency": "monthly",
        "seasonal_adjustment": "seasonally adjusted",
        "source_url": "https://data.bls.gov/timeseries/CUSR0000SA0L1E",
    },
    "CES0000000001": {
        "indicator": "Total nonfarm payroll employment",
        "unit": "Thousands of jobs",
        "frequency": "monthly",
        "seasonal_adjustment": "seasonally adjusted",
        "source_url": "https://data.bls.gov/timeseries/CES0000000001",
    },
    "LNS14000000": {
        "indicator": "Unemployment rate",
        "unit": "Percent",
        "frequency": "monthly",
        "seasonal_adjustment": "seasonally adjusted",
        "source_url": "https://data.bls.gov/timeseries/LNS14000000",
    },
    "CES0500000003": {
        "indicator": "Average hourly earnings, total private",
        "unit": "US dollars per hour",
        "frequency": "monthly",
        "seasonal_adjustment": "seasonally adjusted",
        "source_url": "https://data.bls.gov/timeseries/CES0500000003",
    },
}

BEA_TABLES = {
    "T20304": {
        "frequency": "Q",
        "source_url": "https://www.bea.gov/data/personal-consumption-expenditures-price-index",
    },
    "T10101": {
        "frequency": "Q",
        "source_url": "https://www.bea.gov/data/gdp/gross-domestic-product",
    },
}

BEA_INDICATORS = (
    {
        "key": "pce_price_index",
        "indicator": "PCE price index",
        "table": "T20304",
        "frequency": "quarterly",
        "unit": "Index",
        "line_matches": {"personal consumption expenditures"},
    },
    {
        "key": "core_pce_price_index",
        "indicator": "Core PCE price index, less food and energy",
        "table": "T20304",
        "frequency": "quarterly",
        "unit": "Index",
        "line_matches": {
            "personal consumption expenditures excluding food and energy",
            "personal consumption expenditures less food and energy",
            "pce excluding food and energy",
        },
    },
    {
        "key": "real_gdp_growth",
        "indicator": "Real GDP growth",
        "table": "T10101",
        "frequency": "quarterly",
        "unit": "Percent change, seasonally adjusted annual rate",
        "line_matches": {"gross domestic product"},
    },
)


def provider_status() -> dict[str, dict[str, Any]]:
    return {
        "bls": {
            "configured": True,
            "purpose": "official CPI, employment, unemployment and wage data",
            "authentication_required": False,
        },
        "bea": {
            "configured": bool(os.getenv("BEA_API_KEY")),
            "purpose": "official PCE price index and GDP data",
            "authentication_required": True,
        },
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
        "federal_reserve": {
            "configured": True,
            "purpose": "official FOMC schedule and monetary-policy statements",
            "authentication_required": False,
        },
        "cftc": {
            "configured": True,
            "purpose": "official weekly gold futures positioning",
            "authentication_required": False,
        },
    }


async def _request_json(provider: str, method: str, url: str, **kwargs: Any) -> Any:
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            response = await client.request(method, url, **kwargs)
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


async def _request_text(provider: str, url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.text
    except httpx.TimeoutException as exc:
        raise FeedError(provider, "The data provider request timed out.") from exc
    except httpx.HTTPStatusError as exc:
        raise FeedError(provider, f"The data provider returned HTTP {exc.response.status_code}.") from exc
    except httpx.RequestError as exc:
        raise FeedError(provider, "The data provider could not be reached.") from exc


async def _get_json(provider: str, url: str, params: dict[str, Any]) -> Any:
    return await _request_json(provider, "GET", url, params=params)


async def _post_json(provider: str, url: str, body: dict[str, Any]) -> Any:
    return await _request_json(provider, "POST", url, json=body)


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


def _freshness_threshold_days(setting: str, default: int, provider: str) -> int:
    value = os.getenv(setting, str(default))
    try:
        days = int(value)
    except ValueError as exc:
        raise FeedError(provider, f"{setting} must be a positive number of days.") from exc
    if days <= 0:
        raise FeedError(provider, f"{setting} must be a positive number of days.")
    return days


def _freshness_status(reference_period: str, frequency: str, threshold_days: int, provider: str) -> str:
    try:
        if frequency == "daily":
            observation_date = date.fromisoformat(reference_period)
        elif frequency == "monthly":
            if "M" in reference_period:
                year_text, month_text = reference_period.split("M", 1)
            else:
                year_text, month_text = reference_period.split("-", 1)
            year, month = int(year_text), int(month_text)
            observation_date = date(year, month, 1)
        elif frequency == "quarterly":
            year_text, quarter_text = reference_period.split("Q", 1)
            observation_date = date(int(year_text), (int(quarter_text) - 1) * 3 + 1, 1)
        else:
            raise ValueError("Unsupported data frequency.")
    except (TypeError, ValueError) as exc:
        raise FeedError(provider, "The provider returned an invalid reference period.") from exc

    age_days = (datetime.now(timezone.utc).date() - observation_date).days
    return "stale" if age_days > threshold_days else "delayed"


async def fetch_federal_reserve_updates() -> dict[str, Any]:
    feed_url = "https://www.federalreserve.gov/feeds/press_all.xml"
    content = await _request_text("Federal Reserve", feed_url)
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise FeedError("Federal Reserve", "The Federal Reserve returned an invalid RSS feed.") from exc

    retrieved_at = datetime.now(timezone.utc).isoformat()
    articles = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            published_at = published.astimezone(timezone.utc).isoformat()
        except (TypeError, ValueError, OverflowError):
            published_at = None
        summary = html.unescape(re.sub(r"<[^>]+>", " ", item.findtext("description") or ""))
        articles.append({
            "headline": html.unescape(title),
            "summary": " ".join(summary.split()) or None,
            "source": "Federal Reserve",
            "url": link,
            "source_id": link,
            "source_type": "official",
            "verification_status": "official_publisher",
            "published_at": published_at,
            "retrieved_at": retrieved_at,
        })
    return {
        "articles": articles,
        "provider": "Federal Reserve",
        "source_url": feed_url,
        "status": "live",
        "retrieved_at": retrieved_at,
    }


def _meeting_text(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", value)).strip()


def _fomc_meeting_rows(content: str) -> list[dict[str, Any]]:
    year_sections = list(re.finditer(
        r'<h4>\s*<a id="\d+">\s*(\d{4}) FOMC Meetings\s*</a>\s*</h4>',
        content,
        flags=re.IGNORECASE,
    ))
    meetings = []
    month_pattern = re.compile(
        r'class="fomc-meeting__month[^"]*">\s*(.*?)\s*</div>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    date_pattern = re.compile(
        r'class="fomc-meeting__date[^"]*">\s*(.*?)\s*</div>',
        flags=re.IGNORECASE | re.DOTALL,
    )
    for index, section in enumerate(year_sections):
        section_end = year_sections[index + 1].start() if index + 1 < len(year_sections) else len(content)
        section_text = content[section.end():section_end]
        row_starts = list(re.finditer(r'class="row fomc-meeting"', section_text, flags=re.IGNORECASE))
        for row_index, row_start in enumerate(row_starts):
            row_end = row_starts[row_index + 1].start() if row_index + 1 < len(row_starts) else len(section_text)
            row = section_text[row_start.start():row_end]
            month_match = month_pattern.search(row)
            date_match = date_pattern.search(row)
            if not month_match or not date_match:
                continue
            month = _meeting_text(month_match.group(1))
            date_text = _meeting_text(date_match.group(1))
            day_match = re.match(r"(\d{1,2})(?:\s*[-\u2013]\s*(\d{1,2}))?", date_text)
            try:
                year = int(section.group(1))
                month_number = datetime.strptime(month, "%B").month
                first_day = int(day_match.group(1)) if day_match else 0
                last_day = int(day_match.group(2) or day_match.group(1)) if day_match else 0
                meeting_start = date(year, month_number, first_day)
                meeting_end = date(year, month_number, last_day)
            except (TypeError, ValueError):
                continue
            statement_match = re.search(
                r'href="([^"]*monetary\d{8}[a-z]?\.htm)"',
                row,
                flags=re.IGNORECASE,
            )
            statement_url = urljoin(
                "https://www.federalreserve.gov",
                statement_match.group(1),
            ) if statement_match else None
            decision_date = meeting_end
            if statement_match:
                statement_date = re.search(r"monetary(\d{4})(\d{2})(\d{2})", statement_match.group(1))
                if statement_date:
                    try:
                        decision_date = date(*(int(part) for part in statement_date.groups()))
                    except ValueError:
                        pass
            meetings.append({
                "event": "Federal Open Market Committee meeting",
                "meeting_start": meeting_start.isoformat(),
                "meeting_end": meeting_end.isoformat(),
                "date": decision_date.isoformat(),
                "date_precision": "date_only",
                "status": "released" if statement_url else "scheduled",
                "statement_url": statement_url,
                "source_url": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
                "source_type": "official",
                "provider": "Federal Reserve",
            })
    return meetings


async def fetch_fomc_meetings() -> dict[str, Any]:
    source_url = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
    content = await _request_text("Federal Reserve", source_url)
    meetings = _fomc_meeting_rows(content)
    if not meetings:
        raise FeedError("Federal Reserve", "The Federal Reserve calendar contained no parseable meetings.")
    retrieved_at = datetime.now(timezone.utc).isoformat()
    for meeting in meetings:
        meeting["retrieved_at"] = retrieved_at
    return {
        "events": meetings,
        "provider": "Federal Reserve",
        "source_url": source_url,
        "status": "live",
        "retrieved_at": retrieved_at,
    }


async def fetch_cftc_gold_positioning() -> dict[str, Any]:
    retrieved_at = datetime.now(timezone.utc).isoformat()
    freshness_threshold = _freshness_threshold_days("CFTC_STALE_AFTER_DAYS", 14, "CFTC")
    payload = await _get_json(
        "CFTC",
        "https://publicreporting.cftc.gov/resource/72hh-3qpy.json",
        {
            "$select": (
                "contract_market_name,report_date_as_yyyy_mm_dd,open_interest_all,"
                "m_money_positions_long_all,m_money_positions_short_all,"
                "change_in_m_money_long_all,change_in_m_money_short_all"
            ),
            "$where": "contract_market_name = 'GOLD'",
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": 2,
        },
    )
    if not isinstance(payload, list) or not payload:
        raise FeedError("CFTC", "The CFTC returned no gold positioning reports.")

    def report_values(row: dict[str, Any]) -> dict[str, Any]:
        long_positions = _optional_float(row.get("m_money_positions_long_all"))
        short_positions = _optional_float(row.get("m_money_positions_short_all"))
        if long_positions is None or short_positions is None:
            raise FeedError("CFTC", "The CFTC returned incomplete managed-money positions.")
        report_date = str(row.get("report_date_as_yyyy_mm_dd") or "")[:10]
        try:
            date.fromisoformat(report_date)
        except ValueError as exc:
            raise FeedError("CFTC", "The CFTC returned an invalid report date.") from exc
        open_interest = _optional_float(row.get("open_interest_all"))
        return {
            "report_date": report_date,
            "open_interest": open_interest,
            "managed_money_long": long_positions,
            "managed_money_short": short_positions,
            "managed_money_net": long_positions - short_positions,
            "change_in_managed_money_long": _optional_float(row.get("change_in_m_money_long_all")),
            "change_in_managed_money_short": _optional_float(row.get("change_in_m_money_short_all")),
        }

    latest = report_values(payload[0])
    previous = report_values(payload[1]) if len(payload) > 1 else None
    status = _freshness_status(latest["report_date"], "daily", freshness_threshold, "CFTC")
    if status == "delayed":
        status = "delayed"
    return {
        "provider": "Commodity Futures Trading Commission",
        "status": status,
        "retrieved_at": retrieved_at,
        "positioning": {
            **latest,
            "previous_report_date": previous["report_date"] if previous else None,
            "previous_managed_money_net": previous["managed_money_net"] if previous else None,
            "change_in_managed_money_net": (
                latest["managed_money_net"] - previous["managed_money_net"] if previous else None
            ),
            "freshness_threshold_days": freshness_threshold,
            "published_at": None,
            "publication_timestamp_status": "not_provided_by_dataset",
            "market": "Gold futures, futures-only",
            "report_type": "Disaggregated Commitments of Traders",
            "source_type": "official",
            "verification_status": "verified",
            "source_url": "https://publicreporting.cftc.gov/resource/72hh-3qpy.json",
            "reference_url": "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm",
            "provider": "Commodity Futures Trading Commission",
            "status": status,
            "retrieved_at": retrieved_at,
        },
    }


def _bls_observation_period(observation: dict[str, Any]) -> tuple[int, int]:
    try:
        month = int(str(observation["period"])[1:])
        year = int(observation["year"])
    except (KeyError, TypeError, ValueError) as exc:
        raise FeedError("BLS", "BLS returned an observation with an invalid period.") from exc
    if not 1 <= month <= 12:
        raise FeedError("BLS", "BLS returned a non-monthly observation for a monthly series.")
    return year, month


async def fetch_bls_economic_data() -> dict[str, Any]:
    current_year = datetime.now(timezone.utc).year
    freshness_threshold = _freshness_threshold_days("BLS_STALE_AFTER_DAYS", 90, "BLS")
    body: dict[str, Any] = {
        "seriesid": list(BLS_SERIES),
        "startyear": str(current_year - 1),
        "endyear": str(current_year),
    }
    api_key = os.getenv("BLS_API_KEY")
    if api_key:
        body["registrationkey"] = api_key

    payload = await _post_json(
        "BLS",
        "https://api.bls.gov/publicAPI/v2/timeseries/data/",
        body,
    )
    if not isinstance(payload, dict) or payload.get("status") != "REQUEST_SUCCEEDED":
        message = payload.get("message") if isinstance(payload, dict) else None
        raise FeedError("BLS", str(message or "BLS returned an unsuccessful response.")[:300])
    results = payload.get("Results", {}).get("series")
    if not isinstance(results, list):
        raise FeedError("BLS", "BLS returned an invalid time-series response.")

    returned = {
        item.get("seriesID"): item
        for item in results
        if isinstance(item, dict) and isinstance(item.get("seriesID"), str)
    }
    retrieved_at = datetime.now(timezone.utc).isoformat()
    indicators = []
    for series_id, metadata in BLS_SERIES.items():
        series = returned.get(series_id, {})
        observations = series.get("data", [])
        if not isinstance(observations, list):
            observations = []
        monthly = []
        for observation in observations:
            if not isinstance(observation, dict):
                continue
            try:
                period = _bls_observation_period(observation)
                value = float(observation["value"])
            except (FeedError, KeyError, TypeError, ValueError):
                continue
            monthly.append((period, observation, value))
        monthly.sort(key=lambda entry: entry[0], reverse=True)

        base = {
            "series_id": series_id,
            **metadata,
            "provider": "Bureau of Labor Statistics",
            "source_type": "official",
            "verification_status": "verified",
            "status": "delayed",
            "retrieved_at": retrieved_at,
            "published_at": None,
            "forecast_value": None,
            "revised_value": None,
            "observation_vintage": "latest provider vintage",
            "revision_history_status": "not_available_from_latest_series_response",
        }
        if not monthly:
            indicators.append({
                **base,
                "value": None,
                "reference_period": None,
                "previous_period_value": None,
                "previous_reference_period": None,
                "status": "unavailable",
                "verification_status": "unavailable",
                "message": "BLS returned no monthly observation for this series.",
            })
            continue

        latest_period, latest_observation, latest_value = monthly[0]
        previous = monthly[1] if len(monthly) > 1 else None
        reference_period = f"{latest_period[0]}-{latest_period[1]:02d}"
        indicators.append({
            **base,
            "value": latest_value,
            "reference_period": reference_period,
            "freshness_threshold_days": freshness_threshold,
            "status": _freshness_status(reference_period, "monthly", freshness_threshold, "BLS"),
            "period_name": latest_observation.get("periodName"),
            "previous_period_value": previous[2] if previous else None,
            "previous_reference_period": (
                f"{previous[0][0]}-{previous[0][1]:02d}" if previous else None
            ),
        })

    return {
        "indicators": indicators,
        "provider": "Bureau of Labor Statistics",
        "status": (
            "delayed" if any(item["status"] == "delayed" for item in indicators)
            else "stale" if any(item["status"] == "stale" for item in indicators)
            else "unavailable"
        ),
        "retrieved_at": retrieved_at,
    }


def _bea_rows(payload: Any, table_name: str) -> list[dict[str, Any]]:
    api = payload.get("BEAAPI") if isinstance(payload, dict) else None
    if not isinstance(api, dict):
        raise FeedError("BEA", "BEA returned an invalid API response.")
    error = api.get("Error")
    if error:
        if isinstance(error, dict):
            message = error.get("APIErrorDescription") or error.get("APIErrorCode")
        else:
            message = str(error)
        raise FeedError("BEA", str(message or "BEA rejected the request.")[:300])
    results = api.get("Results")
    rows = results.get("Data") if isinstance(results, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise FeedError("BEA", f"BEA returned invalid data for table {table_name}.")
    return rows


def _bea_period_sort_key(period: Any) -> tuple[int, int]:
    text = str(period or "")
    try:
        year = int(text[:4])
        if len(text) >= 6 and text[4] in ("M", "Q"):
            return year, int(text[5:])
    except ValueError:
        pass
    return -1, -1


def _normalize_bea_line(value: Any) -> str:
    return " ".join(
        str(value or "").lower().replace("(pce)", "").replace("(gdp)", "").split()
    )


def _make_bea_indicator(
    definition: dict[str, Any],
    rows: list[dict[str, Any]],
    retrieved_at: str,
    freshness_threshold: int,
) -> dict[str, Any]:
    matches = [
        row for row in rows
        if _normalize_bea_line(row.get("LineDescription")) in definition["line_matches"]
    ]
    observations = []
    for row in matches:
        value_text = str(row.get("DataValue") or "").replace(",", "").replace("%", "").strip()
        value = _optional_float(value_text)
        period = row.get("TimePeriod")
        period_key = _bea_period_sort_key(period)
        if value is not None and period_key[0] > 0:
            observations.append((period_key, row, value))
    observations.sort(key=lambda entry: entry[0], reverse=True)

    source_url = BEA_TABLES[definition["table"]]["source_url"]
    base = {
        "key": definition["key"],
        "indicator": definition["indicator"],
        "table": definition["table"],
        "unit": definition["unit"],
        "frequency": definition["frequency"],
        "provider": "Bureau of Economic Analysis",
        "source_type": "official",
        "source_url": source_url,
        "verification_status": "verified",
        "status": "delayed",
        "retrieved_at": retrieved_at,
        "published_at": None,
        "forecast_value": None,
        "revised_value": None,
        "observation_vintage": "latest provider vintage",
        "revision_history_status": "not_available_from_latest_series_response",
    }
    if not observations:
        return {
            **base,
            "value": None,
            "reference_period": None,
            "previous_period_value": None,
            "previous_reference_period": None,
            "status": "unavailable",
            "verification_status": "unavailable",
            "message": "BEA returned no matching observation for this indicator.",
        }

    _, latest_row, latest_value = observations[0]
    previous = observations[1] if len(observations) > 1 else None
    reference_period = str(latest_row.get("TimePeriod"))
    return {
        **base,
        "source_id": f"NIPA:{definition['table']}:{latest_row.get('LineNumber', 'unknown')}",
        "value": latest_value,
        "reference_period": reference_period,
        "freshness_threshold_days": freshness_threshold,
        "status": _freshness_status(
            reference_period,
            definition["frequency"],
            freshness_threshold,
            "BEA",
        ),
        "provider_unit": latest_row.get("CL_UNIT"),
        "previous_period_value": previous[2] if previous else None,
        "previous_reference_period": previous[1].get("TimePeriod") if previous else None,
    }


async def fetch_bea_economic_data() -> dict[str, Any]:
    api_key = os.getenv("BEA_API_KEY")
    retrieved_at = datetime.now(timezone.utc).isoformat()
    if not api_key:
        indicators = []
        for definition in BEA_INDICATORS:
            indicators.append({
                "key": definition["key"],
                "indicator": definition["indicator"],
                "value": None,
                "unit": definition["unit"],
                "frequency": definition["frequency"],
                "provider": "Bureau of Economic Analysis",
                "source_type": "official",
                "source_url": BEA_TABLES[definition["table"]]["source_url"],
                "status": "unavailable",
                "verification_status": "unavailable",
                "message": "BEA_API_KEY is not configured.",
                "retrieved_at": retrieved_at,
            })
        return {
            "indicators": indicators,
            "provider": "Bureau of Economic Analysis",
            "status": "unavailable",
            "retrieved_at": retrieved_at,
            "message": "BEA_API_KEY is not configured.",
        }

    current_year = datetime.now(timezone.utc).year
    tables = {}
    table_names = list(BEA_TABLES)
    responses = await asyncio.gather(*(
        _get_json(
            "BEA",
            "https://apps.bea.gov/api/data/",
            {
                "UserID": api_key,
                "method": "GetData",
                "datasetname": "NIPA",
                "TableName": table_name,
                "Frequency": BEA_TABLES[table_name]["frequency"],
                "Year": ",".join(str(year) for year in range(current_year - 2, current_year + 1)),
                "ResultFormat": "JSON",
            },
        )
        for table_name in table_names
    ), return_exceptions=True)
    table_errors: dict[str, str] = {}
    for table_name, response in zip(table_names, responses):
        if isinstance(response, FeedError):
            table_errors[table_name] = str(response)
        elif isinstance(response, Exception):
            raise response
        else:
            try:
                tables[table_name] = _bea_rows(response, table_name)
            except FeedError as exc:
                table_errors[table_name] = str(exc)

    indicators = []
    for definition in BEA_INDICATORS:
        table_name = definition["table"]
        if table_name in table_errors:
            indicators.append({
                "key": definition["key"],
                "indicator": definition["indicator"],
                "value": None,
                "unit": definition["unit"],
                "frequency": definition["frequency"],
                "provider": "Bureau of Economic Analysis",
                "source_type": "official",
                "source_url": BEA_TABLES[table_name]["source_url"],
                "status": "unavailable",
                "verification_status": "unavailable",
                "message": table_errors[table_name],
                "retrieved_at": retrieved_at,
            })
        else:
            threshold = _freshness_threshold_days("BEA_QUARTERLY_STALE_AFTER_DAYS", 180, "BEA")
            indicators.append(_make_bea_indicator(
                definition,
                tables[table_name],
                retrieved_at,
                threshold,
            ))

    return {
        "indicators": indicators,
        "provider": "Bureau of Economic Analysis",
        "status": (
            "delayed" if any(item["status"] == "delayed" for item in indicators)
            else "stale" if any(item["status"] == "stale" for item in indicators)
            else "unavailable"
        ),
        "retrieved_at": retrieved_at,
    }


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
    retrieved_at = datetime.now(timezone.utc).isoformat()
    events = []
    for item in payload:
        event_name = str(item.get("event") or "")
        country = str(item.get("country") or item.get("currency") or "")
        if not event_name or country.upper() not in ("US", "USD", "UNITED STATES"):
            continue
        event_id = f"{item.get('date', '')}:{event_name}"
        forecast = item.get("estimate", item.get("forecast"))
        actual = item.get("actual")
        previous = item.get("previous")
        events.append({
            "id": event_id,
            "source_id": event_id,
            "event": event_name,
            "country": country,
            "date": item.get("date"),
            "previous": previous,
            "previous_provider": "Financial Modeling Prep" if previous is not None else None,
            "forecast": forecast,
            "forecast_provider": "Financial Modeling Prep" if forecast is not None else None,
            "actual": actual,
            "actual_provider": "Financial Modeling Prep" if actual is not None else None,
            "impact": _normalize_impact(item.get("impact")),
            "source": "Financial Modeling Prep",
            "source_type": "secondary",
            "source_url": "https://financialmodelingprep.com/developer/docs",
            "retrieved_at": retrieved_at,
        })
    return {
        "events": events,
        "provider": "Financial Modeling Prep",
        "status": "live",
        "retrieved_at": retrieved_at,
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
    series = (
        ("DGS10", "US 10-year Treasury yield"),
        ("DGS2", "US 2-year Treasury yield"),
    )
    if not api_key:
        return {
            "indicators": [
                {
                    "series": label,
                    "series_id": series_id,
                    "value": None,
                    "unit": "Percent",
                    "frequency": "daily",
                    "source_type": "official",
                    "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
                    **_feed_state(False, "FRED"),
                }
                for series_id, label in series
            ],
            "provider": "FRED",
            "status": "unavailable",
        }

    async def latest_observation(series_id: str, label: str) -> dict[str, Any]:
        freshness_threshold = _freshness_threshold_days("FRED_STALE_AFTER_DAYS", 7, "FRED")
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
            return {
                "series": label,
                "series_id": series_id,
                "value": None,
                "unit": "Percent",
                "frequency": "daily",
                "source_type": "official",
                "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
                "verification_status": "unavailable",
                **_feed_state(True, "FRED", "No observation available."),
            }
        latest = valid[0]
        previous = valid[1] if len(valid) > 1 else None
        latest_value = float(latest["value"])
        freshness_status = _freshness_status(
            str(latest["date"]),
            "daily",
            freshness_threshold,
            "FRED",
        )
        return {
            "series": label,
            "series_id": series_id,
            "value": latest_value,
            "unit": "Percent",
            "frequency": "daily",
            "source_type": "official",
            "source_url": f"https://fred.stlouisfed.org/series/{series_id}",
            "verification_status": "verified",
            "freshness_threshold_days": freshness_threshold,
            "change": latest_value - float(previous["value"]) if previous else None,
            "previous_timestamp": previous.get("date") if previous else None,
            "timestamp": latest["date"],
            **_feed_state(True, "FRED"),
            "status": freshness_status,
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
        "status": (
            "delayed" if any(item["status"] == "delayed" for item in indicators)
            else "stale" if any(item["status"] == "stale" for item in indicators)
            else "unavailable"
        ),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
