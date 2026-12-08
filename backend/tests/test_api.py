import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main as main_module
from app.main import create_app
from app.services import ai_analysis, feeds, groq


async def unavailable_official_data():
    return {
        "bls": {"status": "unavailable", "indicators": []},
        "bea": {"status": "unavailable", "indicators": []},
        "indicators": [],
        "status": "unavailable",
    }


def analysis_bias(direction="mixed"):
    return {
        "direction": direction,
        "confidence": "low",
        "time_horizon": "short_term",
        "supporting_evidence": [],
        "contradicting_evidence": [],
        "confirmation_conditions": [],
        "invalidation_conditions": [],
    }


def valid_ai_analysis():
    bias = analysis_bias()
    return {
        "summary": "Available evidence is mixed.",
        "confirmed_facts": ["Official observation for the supplied period."],
        "unconfirmed_claims": [],
        "what_changed": [],
        "economic_implications": [],
        "market_priced_in": "Insufficient evidence to assess what is priced in.",
        "usd_bias": bias,
        "gold_bias": {**bias, "direction": "neutral"},
        "market_confirmation": {
            "dxy": "unavailable",
            "us_2y_yield": "unavailable",
            "us_10y_yield": "unavailable",
            "gold": "unavailable",
        },
        "scenarios": [],
        "next_things_to_watch": [],
    }


def test_dashboard_never_claims_unavailable_prices_are_live(monkeypatch, tmp_path):
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/dashboard")

    assert response.status_code == 200
    assert response.json()["data_status"] == "unavailable"
    assert {quote["symbol"] for quote in response.json()["quotes"]} == {"XAUUSD", "DXY", "EURUSD"}
    assert all(quote["value"] is None and quote["status"] == "unavailable" for quote in response.json()["quotes"])


def test_provider_status_reports_configuration_without_exposing_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("TWELVEDATA_API_KEY", "sensitive-test-value")
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/provider-status")

    assert response.status_code == 200
    assert response.json()["providers"]["twelve_data"]["configured"] is True
    assert "sensitive-test-value" not in response.text


def test_twelve_data_quote_maps_real_provider_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("TWELVEDATA_API_KEY", "sensitive-test-value")
    monkeypatch.setenv("TWELVEDATA_DATA_STATUS", "live")

    async def fake_get_json(provider, url, params):
        assert params["apikey"] == "sensitive-test-value"
        return {
            "close": "4210.50",
            "change": "12.5",
            "percent_change": "0.3",
            "datetime": "2026-12-08 10:00:00",
        }

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/market/quotes?symbol=XAUUSD")

    assert response.status_code == 200
    assert response.json()["quotes"][0]["value"] == 4210.5
    assert response.json()["quotes"][0]["status"] == "live"
    assert "sensitive-test-value" not in response.text


def test_dashboard_marks_provider_errors_unavailable(monkeypatch, tmp_path):
    async def fail_quotes():
        raise feeds.FeedError("Twelve Data", "provider unavailable")

    async def no_calendar(*args):
        return {"status": "unavailable", "events": []}

    async def no_news():
        return {"status": "unavailable", "articles": []}

    async def no_yields():
        return {"status": "unavailable", "indicators": []}

    monkeypatch.setattr("app.main.fetch_quotes", fail_quotes)
    monkeypatch.setattr("app.main.fetch_calendar", no_calendar)
    monkeypatch.setattr("app.main.fetch_news", no_news)
    monkeypatch.setattr("app.main.fetch_yields", no_yields)
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/dashboard")

    assert response.status_code == 200
    assert response.json()["providers"]["market"] == "unavailable"
    assert response.json()["quotes"] == []


def test_calendar_maps_only_us_events_and_filters_impact(monkeypatch, tmp_path):
    monkeypatch.setenv("FMP_API_KEY", "test-key")

    async def fake_get_json(provider, url, params):
        assert provider == "Financial Modeling Prep"
        assert params["apikey"] == "test-key"
        return [
            {"event": "Nonfarm Payrolls", "country": "US", "date": "2026-12-10T13:30:00Z",
             "actual": 100, "estimate": 90, "previous": 80, "impact": "High"},
            {"event": "Euro CPI", "country": "EU", "date": "2026-12-10T10:00:00Z",
             "actual": 2, "estimate": 2, "previous": 2, "impact": "High"},
            {"event": "Retail Sales", "country": "US", "date": "2026-12-11T13:30:00Z",
             "actual": None, "estimate": 1, "previous": 0.5, "impact": "Low"},
        ]

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/calendar?impact=high")

    assert response.status_code == 200
    assert response.json()["status"] == "live"
    assert len(response.json()["events"]) == 1
    event = response.json()["events"][0]
    assert event["event"] == "Nonfarm Payrolls"
    assert event["forecast"] == 90
    assert event["actual"] == 100
    assert event["forecast_provider"] == "Financial Modeling Prep"
    assert event["source_type"] == "secondary"
    assert event["source_url"].startswith("https://")
    assert event["retrieved_at"]


def test_latest_nfp_uses_calendar_values_and_leaves_missing_revision_null(monkeypatch, tmp_path):
    monkeypatch.setenv("FMP_API_KEY", "test-key")

    async def fake_get_json(provider, url, params):
        release_date = "2026-12-04T13:30:00Z"
        return [
            {"event": "Nonfarm Payrolls", "country": "US", "date": release_date,
             "actual": 100, "estimate": 90, "previous": 80, "impact": "High"},
            {"event": "Unemployment Rate", "country": "US", "date": release_date,
             "actual": 4.1, "estimate": 4.2, "previous": 4.0, "impact": "High"},
            {"event": "Average Hourly Earnings MoM", "country": "US", "date": release_date,
             "actual": 0.3, "estimate": 0.2, "previous": 0.2, "impact": "High"},
        ]

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/nfp/latest")

    assert response.status_code == 200
    result = response.json()
    assert result["data_status"] == "live"
    assert result["components"]["payroll_actual"] == 100
    assert result["components"]["payroll_forecast"] == 90
    assert result["components"]["unemployment_actual"] == 4.1
    assert result["components"]["payroll_previous_revised"] is None


def test_bls_maps_latest_monthly_official_observations(monkeypatch):
    today = datetime.now(timezone.utc).date()
    current_year = today.year
    prior_year, prior_month = (
        (current_year, today.month - 1) if today.month > 1 else (current_year - 1, 12)
    )
    monkeypatch.setenv("BLS_API_KEY", "optional-test-key")

    async def fake_post_json(provider, url, body):
        assert provider == "BLS"
        assert url.endswith("/publicAPI/v2/timeseries/data/")
        assert body["registrationkey"] == "optional-test-key"
        assert body["seriesid"] == list(feeds.BLS_SERIES)
        return {
            "status": "REQUEST_SUCCEEDED",
            "Results": {"series": [{
                "seriesID": "CUSR0000SA0",
                "data": [
                    {"year": str(current_year), "period": "M13", "periodName": "Annual", "value": "999"},
                    {"year": str(current_year), "period": f"M{today.month:02d}", "periodName": "Current", "value": "312.4"},
                    {"year": str(prior_year), "period": f"M{prior_month:02d}", "periodName": "Previous", "value": "311.8"},
                ],
            }]},
        }

    monkeypatch.setattr(feeds, "_post_json", fake_post_json)
    result = asyncio.run(feeds.fetch_bls_economic_data())

    cpi = next(item for item in result["indicators"] if item["series_id"] == "CUSR0000SA0")
    assert result["status"] == "delayed"
    assert cpi["value"] == 312.4
    assert cpi["reference_period"] == f"{current_year}-{today.month:02d}"
    assert cpi["previous_period_value"] == 311.8
    assert cpi["previous_reference_period"] == f"{prior_year}-{prior_month:02d}"
    assert cpi["verification_status"] == "verified"
    assert cpi["source_type"] == "official"
    assert cpi["published_at"] is None


def test_stale_data_uses_configurable_freshness_threshold(monkeypatch):
    monkeypatch.setenv("BLS_STALE_AFTER_DAYS", "30")

    threshold = feeds._freshness_threshold_days("BLS_STALE_AFTER_DAYS", 90, "BLS")

    assert threshold == 30
    assert feeds._freshness_status("2000-01", "monthly", threshold, "BLS") == "stale"


def test_bea_maps_pce_and_gdp_and_keeps_periods_separate(monkeypatch):
    monkeypatch.setenv("BEA_API_KEY", "test-key")

    async def fake_get_json(provider, url, params):
        assert provider == "BEA"
        assert url == "https://apps.bea.gov/api/data/"
        assert params["UserID"] == "test-key"
        if params["TableName"] == "T20304":
            return {"BEAAPI": {"Results": {"Data": [
                {"LineNumber": "1", "LineDescription": "Personal consumption expenditures (PCE)",
                 "TimePeriod": "2026Q2", "DataValue": "123.4", "CL_UNIT": "Index"},
                {"LineNumber": "1", "LineDescription": "Personal consumption expenditures (PCE)",
                 "TimePeriod": "2026Q3", "DataValue": "124.1", "CL_UNIT": "Index"},
                {"LineNumber": "25", "LineDescription": "PCE excluding food and energy",
                 "TimePeriod": "2026Q3", "DataValue": "125.2", "CL_UNIT": "Index"},
            ]}}}
        assert params["TableName"] == "T10101"
        return {"BEAAPI": {"Results": {"Data": [
            {"LineNumber": "1", "LineDescription": "Gross domestic product",
             "TimePeriod": "2026Q2", "DataValue": "3.1"},
            {"LineNumber": "1", "LineDescription": "Gross domestic product",
             "TimePeriod": "2026Q3", "DataValue": "2.8"},
        ]}}}

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    result = asyncio.run(feeds.fetch_bea_economic_data())
    indicators = {item["key"]: item for item in result["indicators"]}

    assert result["status"] == "delayed"
    assert indicators["pce_price_index"]["value"] == 124.1
    assert indicators["pce_price_index"]["previous_period_value"] == 123.4
    assert indicators["pce_price_index"]["reference_period"] == "2026Q3"
    assert indicators["core_pce_price_index"]["value"] == 125.2
    assert indicators["real_gdp_growth"]["value"] == 2.8
    assert indicators["real_gdp_growth"]["previous_reference_period"] == "2026Q2"
    assert indicators["real_gdp_growth"]["provider"] == "Bureau of Economic Analysis"
    assert indicators["real_gdp_growth"]["verification_status"] == "verified"


def test_bea_missing_key_reports_unavailable_without_request(monkeypatch):
    monkeypatch.delenv("BEA_API_KEY", raising=False)

    async def unexpected_request(*args, **kwargs):
        pytest.fail("BEA should not be called without an API key.")

    monkeypatch.setattr(feeds, "_get_json", unexpected_request)
    result = asyncio.run(feeds.fetch_bea_economic_data())

    assert result["status"] == "unavailable"
    assert "BEA_API_KEY is not configured" in result["message"]
    assert all(item["value"] is None for item in result["indicators"])


def test_fred_yields_include_units_period_and_official_source(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "test-key")

    async def fake_get_json(provider, url, params):
        assert provider == "FRED"
        assert params["series_id"] in {"DGS10", "DGS2"}
        return {"observations": [
            {"date": "2026-12-04", "value": "5.01"},
            {"date": "2026-12-03", "value": "5.08"},
        ]}

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    result = asyncio.run(feeds.fetch_yields())
    ten_year = result["indicators"][0]

    assert result["status"] == "delayed"
    assert ten_year["value"] == 5.01
    assert ten_year["unit"] == "Percent"
    assert ten_year["frequency"] == "daily"
    assert ten_year["timestamp"] == "2026-12-04"
    assert ten_year["source_url"] == "https://fred.stlouisfed.org/series/DGS10"
    assert ten_year["verification_status"] == "verified"


def test_official_data_endpoint_combines_providers_and_caches(monkeypatch, tmp_path):
    monkeypatch.setattr(main_module, "_official_data_cache", None)
    calls = {"bls": 0, "bea": 0, "fed": 0, "fomc": 0, "cftc": 0}

    async def bls():
        calls["bls"] += 1
        return {"provider": "Bureau of Labor Statistics", "status": "delayed",
                "indicators": [{"key": "cpi", "value": 312.4}]}

    async def bea():
        calls["bea"] += 1
        return {"provider": "Bureau of Economic Analysis", "status": "unavailable",
                "indicators": [{"key": "pce", "value": None}]}

    async def fed():
        calls["fed"] += 1
        return {"provider": "Federal Reserve", "status": "unavailable", "articles": []}

    async def fomc():
        calls["fomc"] += 1
        return {"provider": "Federal Reserve", "status": "unavailable", "events": []}

    async def cftc():
        calls["cftc"] += 1
        return {"provider": "CFTC", "status": "unavailable", "positioning": None}

    monkeypatch.setattr(main_module, "fetch_bls_economic_data", bls)
    monkeypatch.setattr(main_module, "fetch_bea_economic_data", bea)
    monkeypatch.setattr(main_module, "fetch_federal_reserve_updates", fed)
    monkeypatch.setattr(main_module, "fetch_fomc_meetings", fomc)
    monkeypatch.setattr(main_module, "fetch_cftc_gold_positioning", cftc)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        first = client.get("/api/official-data")
        second = client.get("/api/official-data")

    assert first.status_code == second.status_code == 200
    assert first.json()["status"] == "delayed"
    assert len(first.json()["indicators"]) == 2
    assert calls == {"bls": 1, "bea": 1, "fed": 1, "fomc": 1, "cftc": 1}


def test_analysis_generation_uses_live_provider_facts_and_persists_report(monkeypatch, tmp_path):
    async def quotes():
        return {
            "data_status": "live",
            "retrieved_at": "2026-12-08T06:00:00+00:00",
            "quotes": [{
                "symbol": "XAUUSD", "value": 4200.0, "timestamp": "2026-12-08 06:00:00",
                "provider": "Twelve Data", "status": "live",
            }],
        }

    async def calendar():
        return {
            "status": "live",
            "retrieved_at": "2026-12-08T06:00:00+00:00",
            "events": [{
                "event": "Nonfarm Payrolls", "country": "US", "date": "2026-12-10T13:30:00Z",
                "actual": None, "forecast": 90, "previous": 80, "impact": "high",
            }],
        }

    async def news():
        return {"status": "unavailable", "articles": []}

    async def yields():
        return {"status": "unavailable", "indicators": []}

    monkeypatch.setattr("app.main.fetch_quotes", quotes)
    monkeypatch.setattr("app.main.fetch_calendar", lambda *args: calendar())
    monkeypatch.setattr("app.main.fetch_news", news)
    monkeypatch.setattr("app.main.fetch_yields", yields)
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)

    def fake_analysis(data):
        assert data["selected_event"]["event"] == "Nonfarm Payrolls"
        assert data["market_quotes"][0]["value"] == 4200.0
        return ({
            "usd_direction": "mixed",
            "gold_direction": "mixed",
            "usd_bias": analysis_bias(),
            "gold_bias": analysis_bias(),
            "confidence": "low",
            "economic_explanation": "The release has not occurred; the forecast is not an actual.",
            "supporting_evidence": [],
            "contradicting_evidence": [],
            "market_confirmation": {
                "dxy": "unavailable",
                "treasury_yields": "unavailable",
                "gold": "available",
            },
            "watch_next": ["Wait for the release."],
            "invalidation": "Reassess after actual data is published.",
        }, "test-model")

    monkeypatch.setattr("app.main.generate_fundamental_analysis", fake_analysis)
    database_path = tmp_path / "test.sqlite3"
    with TestClient(create_app(database_path)) as client:
        response = client.post("/api/analysis/generate", json={"event": "Nonfarm Payrolls"})
        second_response = client.post("/api/analysis/generate", json={"event": "Nonfarm Payrolls"})
        history = client.get("/api/reports")
        event_history = client.get(
            f"/api/analysis/event-history/{response.json()['event_id']}"
        )

    assert response.status_code == 200
    assert response.json()["data_status"] == "live"
    assert response.json()["sources"][0]["provider"] == "Twelve Data"
    assert response.json()["event_category"] == "labor"
    assert response.json()["event_status"] == "scheduled"
    assert response.json()["usd_bias"]["time_horizon"] == "short_term"
    assert response.json()["data_quality"]["status"] == "partial"
    assert second_response.status_code == 200
    assert second_response.json()["event_id"] == response.json()["event_id"]
    assert second_response.json()["analysis_version"] == 2
    assert second_response.json()["bias_change"]["changed"] is False
    assert len(history.json()["reports"]) == 2
    assert len(event_history.json()["analyses"]) == 2
    assert history.json()["reports"][0]["analysis"]["gold_direction"] == "mixed"


def test_analysis_is_blocked_when_all_feeds_are_unavailable(monkeypatch, tmp_path):
    async def quotes():
        return {"data_status": "unavailable", "quotes": []}

    async def calendar():
        return {"status": "unavailable", "events": []}

    async def news():
        return {"status": "unavailable", "articles": []}

    async def yields():
        return {"status": "unavailable", "indicators": []}

    monkeypatch.setattr("app.main.fetch_quotes", quotes)
    monkeypatch.setattr("app.main.fetch_calendar", lambda *args: calendar())
    monkeypatch.setattr("app.main.fetch_news", news)
    monkeypatch.setattr("app.main.fetch_yields", yields)
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/generate", json={})

    assert response.status_code == 503
    assert "No usable provider data" in response.json()["error"]["message"]


def test_official_bls_data_can_power_analysis_and_is_saved_as_snapshot(monkeypatch, tmp_path):
    async def no_quotes():
        return {"data_status": "unavailable", "quotes": []}

    async def no_calendar(*args):
        return {"status": "unavailable", "events": []}

    async def no_news():
        return {"status": "unavailable", "articles": []}

    async def no_yields():
        return {"status": "unavailable", "indicators": []}

    official = {
        "bls": {"provider": "Bureau of Labor Statistics", "status": "delayed"},
        "bea": {"provider": "Bureau of Economic Analysis", "status": "unavailable"},
        "status": "delayed",
        "indicators": [{
            "indicator": "CPI, all items",
            "series_id": "CUSR0000SA0",
            "value": 312.4,
            "unit": "Index",
            "reference_period": "2026-10",
            "provider": "Bureau of Labor Statistics",
            "source_type": "official",
            "source_url": "https://data.bls.gov/timeseries/CUSR0000SA0",
            "status": "delayed",
            "retrieved_at": "2026-12-08T07:00:00+00:00",
        }],
    }

    def fake_analysis(data):
        assert data["official_economic_data"][0]["series_id"] == "CUSR0000SA0"
        return ({
            "usd_direction": "mixed", "gold_direction": "mixed",
            "usd_bias": analysis_bias(), "gold_bias": analysis_bias(), "confidence": "low",
            "economic_explanation": "Only one official index is available.",
            "supporting_evidence": [], "contradicting_evidence": [],
            "market_confirmation": {
                "dxy": "unavailable", "treasury_yields": "unavailable", "gold": "unavailable",
            },
            "watch_next": [], "invalidation": "Reassess when more official data is available.",
        }, "test-model")

    monkeypatch.setattr("app.main.fetch_quotes", no_quotes)
    monkeypatch.setattr("app.main.fetch_calendar", no_calendar)
    monkeypatch.setattr("app.main.fetch_news", no_news)
    monkeypatch.setattr("app.main.fetch_yields", no_yields)
    async def official_snapshot():
        return official

    monkeypatch.setattr(main_module, "_official_snapshot", official_snapshot)
    monkeypatch.setattr(main_module, "generate_fundamental_analysis", fake_analysis)

    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/generate", json={})

    assert response.status_code == 200
    report = response.json()
    assert any(source["provider"] == "BLS" for source in report["sources"])
    assert report["source_snapshot"]["official_economic_data"][0]["value"] == 312.4


def test_ai_history_excludes_legacy_demo_reports(monkeypatch, tmp_path):
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        client.post("/api/reports", json={
            "event": "Legacy demo",
            "analysis": {"data_status": "demo", "usd_bias": "bullish"},
        })
        client.post("/api/reports", json={
            "event": "AI report",
            "analysis": {"prompt_version": "fundamental-analysis-v1", "usd_direction": "mixed"},
        })
        reports = client.get("/api/reports?ai_only=true").json()["reports"]
        dashboard = client.get("/api/dashboard").json()

    assert [report["event"] for report in reports] == ["AI report"]
    assert dashboard["latest_analysis"]["event"] == "AI report"


def test_groq_analysis_rejects_invalid_structured_output(monkeypatch):
    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"usd_direction":"sideways"}')
            )])

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ai_analysis, "Groq", FakeGroq)

    def ollama_offline(*args, **kwargs):
        raise ai_analysis.httpx.ConnectError("offline")

    monkeypatch.setattr(ai_analysis.httpx, "post", ollama_offline)
    with pytest.raises(ai_analysis.AnalysisGenerationError) as error:
        ai_analysis.generate_fundamental_analysis({"market_quotes": []})
    assert "Ollama fallback failed" in str(error.value)


def test_groq_analysis_validates_and_returns_structured_output(monkeypatch):
    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            assert kwargs["response_format"] == {"type": "json_object"}
            system_prompt = kwargs["messages"][0]["content"]
            assert "usd_bias, gold_bias, market_confirmation" in system_prompt
            assert "Use [] when an array has no items" in system_prompt
            assert "Keep secondary headlines" in system_prompt
            assert "Do not infer real yields from nominal yields" in system_prompt
            assert "unless it appears in the supplied calendar" in system_prompt
            assert "at most 12 items; scenarios must contain at most 3" in system_prompt
            assert "Treat stale observations as historical, not current" in kwargs["messages"][1]["content"]
            low_bias = {
                "direction": "mixed",
                "confidence": "low",
                "time_horizon": "short_term",
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "confirmation_conditions": [],
                "invalidation_conditions": [],
            }
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps({
                    "summary": "Data is limited.",
                    "confirmed_facts": [{
                        "indicator": "Test observation",
                        "value": 100,
                        "unit": "index",
                        "reference_period": "2026-12",
                        "provider": "Test fixture",
                        "status": "delayed",
                    }],
                    "unconfirmed_claims": [],
                    "what_changed": [],
                    "economic_implications": "Limited data prevents a directional macro conclusion.",
                    "market_priced_in": [],
                    "usd_bias": low_bias,
                    "gold_bias": {**low_bias, "direction": "neutral"},
                    "market_confirmation": {
                        "dxy": "unavailable",
                        "us_2y_yield": "unavailable",
                        "us_10y_yield": "unavailable",
                        "gold": "unavailable",
                    },
                    "scenarios": [{
                        "scenario": "Conditional scenario",
                        "conditions": ["If official data remains unavailable"],
                        "usd_direction": "bearish to neutral",
                        "gold_direction": "mixed",
                        "implications": ["Wait for verified evidence"],
                    }],
                    "next_things_to_watch": ["Wait for verified releases."],
                })
            ))])

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setattr(ai_analysis, "Groq", FakeGroq)

    result, model = ai_analysis.generate_fundamental_analysis({"market_quotes": []})

    assert model == "test-model"
    assert result["gold_direction"] == "neutral"
    assert result["market_confirmation"]["treasury_yields"] == "unavailable"
    assert result["gold_bias"]["time_horizon"] == "short_term"
    assert result["gold_bias"]["confidence"] == "low"
    assert result["market_confirmation"]["us_2y_yield"] == "unavailable"
    assert result["confirmed_facts"] == [
        "Test observation: 100 index; 2026-12; Test fixture; delayed"
    ]
    assert result["market_priced_in"] == "Insufficient evidence to assess what is priced in."
    assert result["economic_implications"] == [
        "Limited data prevents a directional macro conclusion."
    ]
    assert result["scenarios"][0]["conditions"] == "If official data remains unavailable"
    assert result["scenarios"][0]["implications"] == "Wait for verified evidence"
    assert result["scenarios"][0]["usd_direction"] == "mixed"


def test_groq_schema_failure_falls_back_to_ollama(monkeypatch):
    invalid_analysis = valid_ai_analysis()
    invalid_analysis["confirmed_facts"] = [f"Fact {index}" for index in range(13)]

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps(invalid_analysis)
            ))])

    class FakeOllamaResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": json.dumps(valid_ai_analysis())}}

    requests = []

    def fake_post(url, *, json, timeout):
        requests.append((url, json, timeout))
        return FakeOllamaResponse()

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-groq-model")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "test-ollama-model")
    monkeypatch.setattr(ai_analysis, "Groq", FakeGroq)
    monkeypatch.setattr(ai_analysis.httpx, "post", fake_post)

    result, model = ai_analysis.generate_fundamental_analysis({"market_quotes": []})

    assert model == "ollama/test-ollama-model"
    assert result["confirmed_facts"] == ["Official observation for the supplied period."]
    assert requests[0][0] == "http://localhost:11434/api/chat"
    assert requests[0][1]["model"] == "test-ollama-model"
    assert requests[0][1]["format"] == "json"
    assert requests[0][1]["stream"] is False
    assert requests[0][1]["options"]["num_predict"] == 1800
    assert requests[0][1]["options"]["num_ctx"] == 4096
    assert "at most 8 confirmed facts" in requests[0][1]["messages"][0]["content"]


def test_analysis_uses_ollama_when_groq_is_not_configured(monkeypatch):
    class FakeOllamaResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": json.dumps(valid_ai_analysis())}}

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("OLLAMA_MODEL", "local-test-model")
    monkeypatch.setattr(
        ai_analysis.httpx,
        "post",
        lambda *args, **kwargs: FakeOllamaResponse(),
    )

    result, model = ai_analysis.generate_fundamental_analysis({"market_quotes": []})

    assert model == "ollama/local-test-model"
    assert result["summary"] == "Available evidence is mixed."


def test_ollama_input_is_compact_without_losing_official_values():
    data = {
        "market_news": [
            {"headline": f"Headline {index}", "summary": "x" * 500, "source": "Reuters"}
            for index in range(6)
        ],
        "event_developments": [
            {"title": f"Update {index}", "latest_summary": "y" * 500}
            for index in range(6)
        ],
        "official_economic_data": [
            {"indicator": f"Indicator {index}", "value": index}
            for index in range(10)
        ],
    }

    compact = ai_analysis._compact_ollama_data(data)

    assert len(compact["market_news"]) == 4
    assert "summary" not in compact["market_news"][0]
    assert len(compact["event_developments"]) == 4
    assert len(compact["event_developments"][0]["latest_summary"]) == 240
    assert compact["official_economic_data"] == data["official_economic_data"]


def test_federal_reserve_rss_marks_official_updates_and_parses_dates(monkeypatch):
    async def fake_request_text(provider, url):
        assert provider == "Federal Reserve"
        assert url.endswith("/feeds/press_all.xml")
        return """<?xml version="1.0"?>
        <rss><channel><item>
          <title>FOMC statement &amp; policy update</title>
          <link>https://www.federalreserve.gov/newsevents/test.htm</link>
          <description><![CDATA[Official <b>policy</b> update.]]></description>
          <pubDate>Fri, 04 Dec 2026 21:30:00 GMT</pubDate>
        </item></channel></rss>"""

    monkeypatch.setattr(feeds, "_request_text", fake_request_text)
    result = asyncio.run(feeds.fetch_federal_reserve_updates())

    assert result["status"] == "live"
    assert result["articles"][0]["source_type"] == "official"
    assert result["articles"][0]["verification_status"] == "official_publisher"
    assert result["articles"][0]["headline"] == "FOMC statement & policy update"
    assert result["articles"][0]["published_at"] == "2026-12-04T21:30:00+00:00"
    assert result["articles"][0]["summary"] == "Official policy update."


def test_fomc_calendar_parser_preserves_meeting_range_and_decision_link():
    html_content = """
      <h4><a id="123">2026 FOMC Meetings</a></h4>
      <div class="row fomc-meeting">
        <div class="fomc-meeting__month"><strong>January</strong></div>
        <div class="fomc-meeting__date">27-28</div>
        <a href="/newsevents/pressreleases/monetary20260128a.htm">HTML</a>
      </div>
    """

    meeting = feeds._fomc_meeting_rows(html_content)[0]

    assert meeting["meeting_start"] == "2026-01-27"
    assert meeting["meeting_end"] == "2026-01-28"
    assert meeting["date"] == "2026-01-28"
    assert meeting["status"] == "released"
    assert meeting["statement_url"] == "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260128a.htm"
    assert meeting["date_precision"] == "date_only"


def test_cftc_maps_gold_positions_and_week_over_week_net(monkeypatch):
    async def fake_get_json(provider, url, params):
        assert provider == "CFTC"
        assert params["$where"] == "contract_market_name = 'GOLD'"
        return [
            {
                "report_date_as_yyyy_mm_dd": "2026-12-04T00:00:00.000",
                "open_interest_all": "1000",
                "m_money_positions_long_all": "700",
                "m_money_positions_short_all": "250",
                "change_in_m_money_long_all": "20",
                "change_in_m_money_short_all": "5",
            },
            {
                "report_date_as_yyyy_mm_dd": "2026-11-27T00:00:00.000",
                "open_interest_all": "980",
                "m_money_positions_long_all": "650",
                "m_money_positions_short_all": "240",
                "change_in_m_money_long_all": "10",
                "change_in_m_money_short_all": "8",
            },
        ]

    monkeypatch.setattr(feeds, "_get_json", fake_get_json)
    result = asyncio.run(feeds.fetch_cftc_gold_positioning())
    positioning = result["positioning"]

    assert positioning["managed_money_net"] == 450
    assert positioning["previous_managed_money_net"] == 410
    assert positioning["change_in_managed_money_net"] == 40
    assert positioning["report_date"] == "2026-12-04"
    assert positioning["published_at"] is None
    assert positioning["verification_status"] == "verified"


def test_developments_deduplicate_sources_and_keep_material_updates(monkeypatch, tmp_path):
    official_article = {
        "headline": "Federal Reserve signals rate decision after inflation release",
        "summary": "Official update.",
        "source": "Federal Reserve",
        "url": "https://www.federalreserve.gov/newsevents/pressreleases/test.htm",
        "source_type": "official",
        "published_at": "2026-12-08T10:00:00+00:00",
        "retrieved_at": "2026-12-08T10:01:00+00:00",
    }
    secondary_article = {
        "headline": "Federal Reserve signals rate decision after inflation release",
        "summary": "Secondary report.",
        "source": "Finnhub",
        "url": "https://example.test/market-story",
        "source_type": "secondary",
        "published_at": "2026-12-08T10:02:00+00:00",
        "retrieved_at": "2026-12-08T10:03:00+00:00",
    }

    async def federal():
        return {"status": "live", "articles": [official_article]}

    async def news():
        return {"status": "live", "articles": [secondary_article]}

    monkeypatch.setattr(main_module, "fetch_federal_reserve_updates", federal)
    monkeypatch.setattr(main_module, "fetch_news", news)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        first = client.get("/api/developments")
        second = client.get("/api/developments")
        detail = client.get(f"/api/developments/{first.json()['developments'][0]['id']}")

    assert first.status_code == second.status_code == detail.status_code == 200
    assert len(first.json()["developments"]) == 1
    item = first.json()["developments"][0]
    assert item["category"] == "central_bank"
    assert item["status"] == "official_update"
    assert item["source_count"] == 2
    assert item["material_revision"] == 1
    assert second.json()["developments"][0]["source_count"] == 2
    assert len(detail.json()["updates"]) == 2
    assert any(update["verification_status"] == "official_publisher" for update in detail.json()["updates"])


def test_official_material_update_advances_existing_event_timeline(monkeypatch, tmp_path):
    articles = [{
        "headline": "Federal Reserve signals rate decision after inflation release",
        "summary": "Official update.",
        "source": "Federal Reserve",
        "url": "https://www.federalreserve.gov/newsevents/pressreleases/first.htm",
        "source_type": "official",
        "published_at": "2026-12-08T10:00:00+00:00",
        "retrieved_at": "2026-12-08T10:01:00+00:00",
    }]

    async def federal():
        return {"status": "live", "articles": articles}

    async def no_news():
        return {"status": "unavailable", "articles": []}

    monkeypatch.setattr(main_module, "fetch_federal_reserve_updates", federal)
    monkeypatch.setattr(main_module, "fetch_news", no_news)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        first = client.get("/api/developments").json()["developments"][0]
        articles[:] = [{
            "headline": "Federal Reserve confirms rate decision after inflation release",
            "summary": "Official decision confirmed.",
            "source": "Federal Reserve",
            "url": "https://www.federalreserve.gov/newsevents/pressreleases/second.htm",
            "source_type": "official",
            "published_at": "2026-12-08T11:00:00+00:00",
            "retrieved_at": "2026-12-08T11:01:00+00:00",
        }]
        second = client.get("/api/developments").json()["developments"][0]
        detail = client.get(f"/api/developments/{first['id']}").json()

    assert second["id"] == first["id"]
    assert second["source_count"] == 2
    assert second["material_revision"] == 2
    assert second["material_update"] is True
    assert len(detail["updates"]) == 2
    assert detail["updates"][-1]["material_reason"]


def test_non_macro_federal_reserve_press_item_is_not_listed_as_breaking(monkeypatch, tmp_path):
    async def federal():
        return {
            "status": "live",
            "articles": [{
                "headline": "Federal Reserve Board approves application by regional bank",
                "summary": "Corporate application notice.",
                "source": "Federal Reserve",
                "url": "https://www.federalreserve.gov/newsevents/test.htm",
                "source_type": "official",
                "published_at": "2026-12-08T10:00:00+00:00",
                "retrieved_at": "2026-12-08T10:01:00+00:00",
            }],
        }

    async def no_news():
        return {"status": "unavailable", "articles": []}

    monkeypatch.setattr(main_module, "fetch_federal_reserve_updates", federal)
    monkeypatch.setattr(main_module, "fetch_news", no_news)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/developments")

    assert response.status_code == 200
    assert response.json()["developments"] == []


def test_unknown_user_event_focus_is_not_treated_as_provider_data(monkeypatch, tmp_path):
    async def no_quotes():
        return {"data_status": "unavailable", "quotes": []}

    async def no_calendar(*args):
        return {"status": "unavailable", "events": []}

    async def no_news():
        return {"status": "unavailable", "articles": []}

    async def no_yields():
        return {"status": "unavailable", "indicators": []}

    monkeypatch.setattr("app.main.fetch_quotes", no_quotes)
    monkeypatch.setattr("app.main.fetch_calendar", no_calendar)
    monkeypatch.setattr("app.main.fetch_news", no_news)
    monkeypatch.setattr("app.main.fetch_yields", no_yields)
    monkeypatch.setattr(main_module, "_official_snapshot", unavailable_official_data)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/generate", json={"event": "Unverified custom event"})

    assert response.status_code == 503
    assert "No usable provider data" in response.json()["error"]["message"]


def test_groq_status_does_not_expose_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-secret")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_MODEL", "local-test-model")
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/llm/status")

    assert response.status_code == 200
    assert response.json() == {
        "provider": "groq",
        "configured": True,
        "model": "test-model",
        "fallback_provider": "ollama",
        "fallback_model": "local-test-model",
        "fallback_enabled": True,
    }
    assert "test-secret" not in response.text


def test_groq_prompt_test_requires_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/groq", json={"prompt": "Test"})

    assert response.status_code == 503
    assert "GROQ_API_KEY" in response.json()["error"]["message"]


def test_groq_prompt_test_returns_model_output(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-secret")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setattr("app.main.generate_groq_response", lambda *args: "Test response")
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/groq", json={
            "prompt": "Summarize this",
            "context": "Evidence provided by user",
        })

    assert response.status_code == 200
    assert response.json() == {
        "provider": "groq",
        "model": "test-model",
        "response": "Test response",
        "data_status": "model_generated_unverified",
    }


def test_groq_service_sends_prompt_to_configured_model(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            self.request = kwargs
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content="Model output")
            )])

    completions = FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    monkeypatch.setattr(groq, "Groq", lambda **kwargs: client)

    response = groq.generate_groq_response("key", "model", "Summarize", "Test context")

    assert response == "Model output"
    assert completions.request["model"] == "model"
    assert completions.request["messages"][1]["content"] == "Context:\nTest context\n\nPrompt:\nSummarize"


def test_nfp_analysis_calculates_surprises_and_persists_report(tmp_path):
    database_path = tmp_path / "test.sqlite3"
    with TestClient(create_app(database_path)) as client:
        response = client.post("/api/nfp/analyse", json={
            "payroll_actual": 0,
            "payroll_forecast": 75,
            "unemployment_actual": 4.2,
            "unemployment_forecast": 4.1,
            "hourly_earnings_mom_actual": 0.3,
            "hourly_earnings_mom_forecast": 0.3,
            "payroll_previous": 64,
            "payroll_previous_revised": 70,
        })
        analysis = response.json()
        stored = client.get(f"/api/analysis/{analysis['id']}")
        reports = client.get("/api/reports")

    assert response.status_code == 200
    assert analysis["surprises"]["payrolls"] == -75
    assert analysis["surprises"]["payrolls_percent"] == -100
    assert analysis["surprises"]["hourly_earnings_mom"] == 0
    assert analysis["surprises"]["payroll_revision"] == 6
    assert analysis["data_quality"]["inputs_available"] == 3
    assert analysis["source"]["name"] is None
    assert stored.status_code == 200
    assert stored.json()["analysis"]["surprises"]["payrolls"] == -75
    assert len(reports.json()["reports"]) == 1
    with TestClient(create_app(database_path)) as reopened_client:
        persisted = reopened_client.get(f"/api/analysis/{analysis['id']}")
    assert persisted.status_code == 200


def test_missing_nfp_values_remain_null(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        latest = client.get("/api/nfp/latest").json()
        analysis = client.post("/api/nfp/analyse", json={}).json()

    assert latest["components"]["payroll_actual"] is None
    assert analysis["surprises"]["payrolls"] is None
    assert analysis["usd_bias"] == "mixed"


def test_combined_analysis_does_not_override_conflicting_evidence(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/combined", json={
            "event": "US_NFP",
            "xauusd_technical_confirmation": "bullish",
            "evidence": [
                {"category": "payrolls", "description": "Strong payrolls", "direction": "usd_bullish"},
                {"category": "wages", "description": "Cool wages", "direction": "usd_bearish"},
            ],
        })

    assert response.status_code == 200
    assert response.json()["usd_bias"] == "mixed"
    assert response.json()["xauusd_bias"] == "mixed"


def test_invalid_ohlc_payload_is_rejected_with_consistent_error(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/technical", json={
            "instrument": "XAUUSD",
            "timeframe": "H1",
            "bars": [{"timestamp": "2026-12-07T10:00:00Z"}],
        })

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_invalid_ohlc_range_is_rejected(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/technical", json={
            "instrument": "XAUUSD",
            "timeframe": "H1",
            "bars": [
                {"timestamp": "2026-12-07T10:00:00Z", "open": 10, "high": 12, "low": 9, "close": 11},
                {"timestamp": "2026-12-07T11:00:00Z", "open": 10, "high": 8, "low": 9, "close": 10},
            ],
        })

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
