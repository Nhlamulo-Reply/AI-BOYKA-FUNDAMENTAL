from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import ai_analysis, feeds, groq


def test_dashboard_never_claims_unavailable_prices_are_live(tmp_path):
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

    def fake_analysis(data):
        assert data["selected_event"]["event"] == "Nonfarm Payrolls"
        assert data["market_quotes"][0]["value"] == 4200.0
        return ({
            "usd_direction": "mixed",
            "gold_direction": "mixed",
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
        history = client.get("/api/reports")

    assert response.status_code == 200
    assert response.json()["data_status"] == "live"
    assert response.json()["sources"][0]["provider"] == "Twelve Data"
    assert len(history.json()["reports"]) == 1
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
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.post("/api/analysis/generate", json={})

    assert response.status_code == 503
    assert "No usable provider data" in response.json()["error"]["message"]


def test_ai_history_excludes_legacy_demo_reports(tmp_path):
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
    with pytest.raises(ai_analysis.AnalysisGenerationError):
        ai_analysis.generate_fundamental_analysis({"market_quotes": []})


def test_groq_analysis_validates_and_returns_structured_output(monkeypatch):
    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def create(self, **kwargs):
            assert kwargs["response_format"] == {"type": "json_object"}
            system_prompt = kwargs["messages"][0]["content"]
            assert "JSON arrays of strings" in system_prompt
            assert "use [] when there are no items" in system_prompt
            assert "Do not infer real yields from nominal yields" in system_prompt
            assert "unless it appears in the supplied calendar" in system_prompt
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"usd_direction":"mixed","gold_direction":"neutral","confidence":"low",'
                        '"economic_explanation":"Data is limited.","supporting_evidence":[]'
                        ',"contradicting_evidence":[],"market_confirmation":{"dxy":"unavailable",'
                        '"treasury_yields":"unavailable","gold":"unavailable"},'
                        '"watch_next":["Wait for verified releases."],'
                        '"invalidation":"Reassess when new data arrives."}'
            ))])

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    monkeypatch.setattr(ai_analysis, "Groq", FakeGroq)

    result, model = ai_analysis.generate_fundamental_analysis({"market_quotes": []})

    assert model == "test-model"
    assert result["gold_direction"] == "neutral"
    assert result["market_confirmation"]["treasury_yields"] == "unavailable"


def test_groq_status_does_not_expose_api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test-secret")
    monkeypatch.setenv("GROQ_MODEL", "test-model")
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        response = client.get("/api/llm/status")

    assert response.status_code == 200
    assert response.json() == {"provider": "groq", "configured": True, "model": "test-model"}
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
