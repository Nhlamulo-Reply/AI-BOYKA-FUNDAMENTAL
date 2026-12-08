from __future__ import annotations

import json
import os
import sqlite3
import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from groq import GroqError
from pydantic import BaseModel, Field
from starlette.status import HTTP_404_NOT_FOUND

from app.services.analysis import (
    Evidence,
    FundamentalAnalysisInput,
    NfpAnalysisInput,
    TechnicalAnalysisInput,
    _score_assessment,
    analyse_nfp,
)
from app.services.groq import generate_groq_response
from app.services.ai_analysis import (
    DEFAULT_GROQ_MODEL,
    AnalysisGenerationError,
    generate_fundamental_analysis,
)
from app.services.feeds import (
    FeedError,
    fetch_calendar,
    fetch_candles,
    fetch_latest_nfp,
    fetch_news,
    fetch_quotes,
    fetch_yields,
    provider_status,
)

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "atlas.sqlite3"


class ReportCreate(BaseModel):
    event: str = Field(min_length=1, max_length=120)
    analysis: dict[str, Any]


class CombinedAnalysisInput(BaseModel):
    event: str = Field(min_length=1, max_length=120)
    evidence: list[Evidence] = Field(min_length=1, max_length=30)
    xauusd_technical_confirmation: Literal["pending", "bullish", "bearish", "mixed"] = "pending"


class GroqTestInput(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    context: str | None = Field(default=None, max_length=8000)


class AnalysisRequest(BaseModel):
    event: str | None = Field(default=None, max_length=120)


class DatabaseConnection:
    def __init__(self, connection: Any, postgres: bool):
        self.connection = connection
        self.postgres = postgres

    def execute(self, query: str, parameters: tuple = ()):
        if self.postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, parameters)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


def _initialize_database(database_path: Path | None, database_url: str | None) -> None:
    schema = """
        CREATE TABLE IF NOT EXISTS reports (
            id TEXT PRIMARY KEY,
            event TEXT NOT NULL,
            analysis_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """
    if database_url:
        import psycopg

        with psycopg.connect(database_url) as connection:
            connection.execute(schema)
        return
    if database_path is None:
        raise RuntimeError("No database location is configured.")
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute(schema)


def _get_database(request: Request):
    database_url = request.app.state.database_url
    if database_url:
        import psycopg
        from psycopg.rows import dict_row

        connection = DatabaseConnection(
            psycopg.connect(database_url, row_factory=dict_row), postgres=True
        )
    else:
        raw_connection = sqlite3.connect(
            request.app.state.database_path, check_same_thread=False
        )
        raw_connection.row_factory = sqlite3.Row
        connection = DatabaseConnection(raw_connection, postgres=False)
    try:
        yield connection
    finally:
        connection.close()


def _store_report(connection: DatabaseConnection, event: str, analysis: dict[str, Any]) -> dict[str, Any]:
    report_id = str(analysis.get("id") or uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    analysis["id"] = report_id
    encoded_analysis = jsonable_encoder(analysis)
    connection.execute(
        "INSERT INTO reports (id, event, analysis_json, created_at) VALUES (?, ?, ?, ?)",
        (report_id, event, json.dumps(encoded_analysis), created_at),
    )
    connection.commit()
    return {"id": report_id, "event": event, "created_at": created_at, "analysis": encoded_analysis}


def _report_from_row(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event": row["event"],
        "created_at": row["created_at"],
        "analysis": json.loads(row["analysis_json"]),
    }


async def _capture_feed(awaitable, provider: str, collection: str) -> dict[str, Any]:
    try:
        return await awaitable
    except FeedError as exc:
        return {
            collection: [],
            "provider": provider,
            "status": "unavailable",
            "message": str(exc),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }


async def _provider_snapshot() -> tuple[dict, dict, dict, dict]:
    today = datetime.now(timezone.utc).date()
    return tuple(await asyncio.gather(
        _capture_feed(fetch_quotes(), "Twelve Data", "quotes"),
        _capture_feed(fetch_calendar(today - timedelta(days=14), today + timedelta(days=14)),
                      "Financial Modeling Prep", "events"),
        _capture_feed(fetch_news(), "Finnhub", "articles"),
        _capture_feed(fetch_yields(), "FRED", "indicators"),
    ))


def create_app(database_path: str | Path | None = None) -> FastAPI:
    database_url = os.getenv("DATABASE_URL") if database_path is None else None
    resolved_database_path = (
        None if database_url
        else Path(database_path or os.getenv("ATLAS_DATABASE_PATH", DEFAULT_DATABASE_PATH))
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _initialize_database(app.state.database_path, app.state.database_url)
        yield

    app = FastAPI(
        title="AI Fundamentals API",
        version="0.1.0",
        description="AI Fundamentals API for live provider data and Groq-powered analysis.",
        lifespan=lifespan,
    )
    app.state.database_path = resolved_database_path
    app.state.database_url = database_url
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in os.getenv(
            "ATLAS_CORS_ORIGINS",
            "http://127.0.0.1:4173,http://localhost:4173",
        ).split(",")],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(HTTPException)
    async def http_error_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": exc.detail}},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": jsonable_encoder(exc.errors())}},
        )

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "service": "atlas-api",
            "data_providers": "configured" if any(
                item["configured"] for item in provider_status().values()
            ) else "not_configured",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/api/provider-status")
    def get_provider_status():
        return {
            "providers": provider_status(),
            "storage": "PostgreSQL" if app.state.database_url else "SQLite local",
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/api/llm/status")
    def llm_status():
        return {
            "provider": "groq",
            "configured": bool(os.getenv("GROQ_API_KEY")),
            "model": os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
        }

    @app.post("/api/analysis/groq")
    def test_groq(payload: GroqTestInput):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise HTTPException(503, "Groq is not configured; set GROQ_API_KEY in backend/.env.")

        model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
        try:
            response = generate_groq_response(api_key, model, payload.prompt, payload.context)
        except GroqError as exc:
            raise HTTPException(502, "Groq request failed; check the API key, model name, and provider availability.") from exc
        if not response.strip():
            raise HTTPException(502, "Groq returned an empty response.")

        return {
            "provider": "groq",
            "model": model,
            "response": response,
            "data_status": "model_generated_unverified",
        }

    @app.post("/api/analysis/generate")
    async def generate_analysis(
        payload: AnalysisRequest,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        quotes, calendar_data, news_data, yields_data = await _provider_snapshot()
        calendar_events = calendar_data.get("events", [])
        selected_event = next(
            (event for event in calendar_events
             if payload.event and event["event"].casefold() == payload.event.casefold()),
            None,
        )
        if payload.event and selected_event is None:
            raise HTTPException(404, "The selected event was not found in the available provider calendar data.")
        live_quotes = [
            {key: quote.get(key) for key in (
                "symbol", "provider_symbol", "value", "change", "change_percent", "timestamp", "provider"
            )}
            for quote in quotes.get("quotes", []) if quote.get("value") is not None
        ]
        live_yields = [
            {key: item.get(key) for key in (
                "series", "value", "change", "timestamp", "previous_timestamp", "provider"
            )}
            for item in yields_data.get("indicators", []) if item.get("value") is not None
        ]
        usable_news = [
            {key: article.get(key) for key in ("headline", "summary", "source", "url", "published_at")}
            for article in news_data.get("articles", [])[:10]
        ]
        provider_data = {
            "selected_event": selected_event,
            "calendar_events": calendar_events[:20],
            "market_quotes": live_quotes,
            "treasury_yields": live_yields,
            "market_news": usable_news,
            "provider_status": {
                "market": quotes.get("data_status", "unavailable"),
                "calendar": calendar_data.get("status", "unavailable"),
                "news": news_data.get("status", "unavailable"),
                "yields": yields_data.get("status", "unavailable"),
            },
        }
        has_real_data = bool(
            selected_event
            or live_quotes
            or live_yields
            or usable_news
            or (calendar_data.get("status") == "live" and calendar_events)
        )
        if not has_real_data:
            raise HTTPException(
                503,
                "No usable provider data is available for analysis. Configure at least one data provider and try again.",
            )
        try:
            result, model = await asyncio.to_thread(generate_fundamental_analysis, provider_data)
        except AnalysisGenerationError as exc:
            raise HTTPException(503, str(exc)) from exc
        except GroqError as exc:
            raise HTTPException(502, "Groq analysis failed; check the configured model and provider availability.") from exc

        sources = []
        for name, url, state in (
            ("Twelve Data", "https://twelvedata.com/", quotes),
            ("Financial Modeling Prep", "https://financialmodelingprep.com/", calendar_data),
            ("Finnhub", "https://finnhub.io/", news_data),
            ("FRED", "https://fred.stlouisfed.org/", yields_data),
        ):
            status = state.get("status", state.get("data_status", "unavailable"))
            if status in ("live", "delayed"):
                sources.append({
                    "provider": name,
                    "url": url,
                    "status": status,
                    "retrieved_at": state.get("retrieved_at"),
                })
        event_name = payload.event or "Current US macro conditions"
        analysis_data_status = "live" if any(source["status"] == "live" for source in sources) else "delayed"
        analysis = {
            **result,
            "id": str(uuid4()),
            "event": event_name,
            "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
            "data_status": analysis_data_status,
            "sources": sources,
            "model": model,
            "prompt_version": "fundamental-analysis-v1",
        }
        _store_report(connection, event_name, analysis)
        return analysis

    @app.get("/api/dashboard")
    async def dashboard(connection: DatabaseConnection = Depends(_get_database)):
        quotes, calendar_data, news_data, yields_data = await _provider_snapshot()
        events = calendar_data.get("events", [])
        now = datetime.now(timezone.utc)
        upcoming_events = []
        for event in events:
            try:
                event_time = datetime.fromisoformat(str(event.get("date", "")).replace("Z", "+00:00"))
                if event_time.tzinfo is None:
                    event_time = event_time.replace(tzinfo=timezone.utc)
                if event_time >= now:
                    upcoming_events.append((event_time, event))
            except ValueError:
                continue
        upcoming_events.sort(key=lambda item: item[0])
        latest = connection.execute(
            "SELECT id, event, analysis_json, created_at FROM reports "
            "WHERE analysis_json LIKE '%\"prompt_version\"%' "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        return {
            "data_status": quotes.get("data_status", "unavailable"),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "quotes": quotes.get("quotes", []),
            "market": {
                "quotes": quotes.get("quotes", []),
                "yields": yields_data.get("indicators", []),
            },
            "next_high_impact_event": next(
                (event for _, event in upcoming_events if event.get("impact") == "high"), None
            ),
            "latest_news": news_data.get("articles", [])[:5],
            "latest_analysis": _report_from_row(latest) if latest else None,
            "providers": {
                "market": quotes.get("data_status", "unavailable"),
                "calendar": calendar_data.get("status", "unavailable"),
                "news": news_data.get("status", "unavailable"),
                "yields": yields_data.get("status", "unavailable"),
            },
        }

    @app.get("/api/market/quotes")
    async def market_quotes(symbol: str | None = None):
        result = await fetch_quotes()
        if symbol:
            result["quotes"] = [
                quote for quote in result["quotes"]
                if quote["symbol"].casefold() == symbol.casefold()
            ]
        return result

    @app.get("/api/market/candles")
    async def market_candles(
        symbol: str = "XAU/USD",
        interval: Literal["1min", "5min", "15min", "30min", "1h", "4h", "1day"] = "1h",
        outputsize: Annotated[int, Query(ge=2, le=500)] = 100,
    ):
        try:
            return await fetch_candles(symbol, interval, outputsize)
        except FeedError as exc:
            raise HTTPException(503, f"{exc.provider}: {exc}") from exc

    @app.get("/api/calendar")
    async def calendar(
        currency: str | None = None,
        impact: Literal["low", "medium", "high"] | None = None,
        start: date | None = None,
        end: date | None = None,
    ):
        try:
            result = await fetch_calendar(start, end)
        except FeedError as exc:
            return {
                "events": [],
                "provider": exc.provider,
                "status": "unavailable",
                "message": str(exc),
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }
        events = result["events"]
        if currency:
            events = [item for item in events if item["country"].casefold() == currency.casefold()]
        if impact:
            events = [item for item in events if item["impact"] == impact]
        result["events"] = events
        result["filters"] = {"currency": currency, "impact": impact, "start": start, "end": end}
        return result

    @app.get("/api/news")
    async def news():
        try:
            return await fetch_news()
        except FeedError as exc:
            return {
                "articles": [],
                "provider": exc.provider,
                "status": "unavailable",
                "message": str(exc),
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }

    @app.get("/api/macro")
    async def macro():
        try:
            return await fetch_yields()
        except FeedError as exc:
            return {
                "indicators": [],
                "provider": exc.provider,
                "status": "unavailable",
                "message": str(exc),
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }

    @app.get("/api/events/{event_id}")
    async def event_detail(event_id: str):
        today = datetime.now(timezone.utc).date()
        try:
            data = await fetch_calendar(today - timedelta(days=14), today + timedelta(days=14))
        except FeedError as exc:
            raise HTTPException(503, f"{exc.provider}: {exc}") from exc
        if data.get("status") != "live":
            raise HTTPException(503, data.get("message", "The economic calendar feed is unavailable."))
        event = next(
            (item for item in data["events"]
             if item["id"] == event_id or item["event"].casefold() == event_id.casefold()),
            None,
        )
        if event is None:
            raise HTTPException(HTTP_404_NOT_FOUND, f"Event '{event_id}' was not found in the provider calendar.")
        return event

    @app.get("/api/nfp/latest")
    async def latest_nfp():
        try:
            return await fetch_latest_nfp()
        except FeedError as exc:
            raise HTTPException(503, f"{exc.provider}: {exc}") from exc

    @app.post("/api/nfp/analyse")
    def analyse_latest_nfp(
        payload: NfpAnalysisInput,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        analysis = analyse_nfp(payload)
        _store_report(connection, "US_NFP", analysis)
        return analysis

    @app.post("/api/analysis/fundamental")
    def analyse_fundamentals(
        payload: FundamentalAnalysisInput,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        analysis = _score_assessment(payload.event, payload.evidence, "user_supplied_unverified")
        _store_report(connection, payload.event, analysis)
        return analysis

    @app.post("/api/analysis/technical")
    def analyse_technical(
        payload: TechnicalAnalysisInput,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        prior = payload.bars[-2]
        latest = payload.bars[-1]
        direction = "range_or_no_break"
        if latest.close > prior.high:
            direction = "potential_bullish_level_break_unconfirmed"
        elif latest.close < prior.low:
            direction = "potential_bearish_level_break_unconfirmed"
        analysis = {
            "id": str(uuid4()),
            "event": "technical_scan",
            "analysis_timestamp": datetime.now(timezone.utc).isoformat(),
            "data_status": "user_supplied_unverified",
            "instrument": payload.instrument,
            "timeframe": payload.timeframe,
            "source_name": payload.source_name,
            "bars_received": len(payload.bars),
            "latest_bar_timestamp": latest.timestamp.isoformat(),
            "potential_level_break": direction,
            "confirmed_bos_or_choch": False,
            "note": "A close beyond the prior bar range alone is not confirmation of market structure or a trade signal.",
        }
        _store_report(connection, "technical_scan", analysis)
        return analysis

    @app.post("/api/analysis/combined")
    def analyse_combined(
        payload: CombinedAnalysisInput,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        analysis = _score_assessment(payload.event, payload.evidence, "user_supplied_unverified")
        confirmation = payload.xauusd_technical_confirmation
        expected_confirmation = {"bullish": "bearish", "bearish": "bullish"}.get(analysis["usd_bias"])
        market_conflict = (
            expected_confirmation is not None
            and confirmation not in ("pending", "mixed", expected_confirmation)
        )
        if confirmation == "mixed" or market_conflict:
            analysis["usd_bias"] = "mixed"
            analysis["xauusd_bias"] = "mixed"
            analysis["confidence"] = "low"
            analysis["summary"] = "Supplied evidence and technical confirmation conflict; assessment remains mixed."
        elif confirmation == "pending":
            analysis["confidence"] = "low"
        analysis["market_confirmation"]["xauusd_technical"] = confirmation
        _store_report(connection, payload.event, analysis)
        return analysis

    @app.post("/api/reports", status_code=201)
    def create_report(
        payload: ReportCreate,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        report = _store_report(connection, payload.event, payload.analysis)
        return report

    @app.get("/api/reports")
    def list_reports(
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        ai_only: bool = False,
        connection: DatabaseConnection = Depends(_get_database),
    ):
        if ai_only:
            rows = connection.execute(
                "SELECT id, event, analysis_json, created_at FROM reports "
                "WHERE analysis_json LIKE ? ORDER BY created_at DESC LIMIT ?",
                ('%"prompt_version"%', limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT id, event, analysis_json, created_at FROM reports ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return {"reports": [_report_from_row(row) for row in rows]}

    @app.get("/api/analysis/{analysis_id}")
    def get_analysis(
        analysis_id: str,
        connection: DatabaseConnection = Depends(_get_database),
    ):
        row = connection.execute(
            "SELECT id, event, analysis_json, created_at FROM reports WHERE id = ?",
            (analysis_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(HTTP_404_NOT_FOUND, f"Analysis '{analysis_id}' was not found.")
        return _report_from_row(row)

    return app


app = create_app()
