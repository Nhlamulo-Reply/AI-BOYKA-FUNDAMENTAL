from __future__ import annotations

import asyncio
import copy
import json
import os
import sqlite3
import time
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
    DEFAULT_OLLAMA_MODEL,
    AnalysisGenerationError,
    generate_fundamental_analysis,
)
from app.services.events import classify_event, event_identifier, headline_similarity, normalize_headline
from app.services.feeds import (
    FeedError,
    fetch_calendar,
    fetch_bea_economic_data,
    fetch_bls_economic_data,
    fetch_candles,
    fetch_cftc_gold_positioning,
    fetch_federal_reserve_updates,
    fetch_fomc_meetings,
    fetch_latest_nfp,
    fetch_news,
    fetch_quotes,
    fetch_yields,
    provider_status,
)

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "atlas.sqlite3"
OFFICIAL_DATA_CACHE_TTL_SECONDS = 900
OFFICIAL_DATA_ERROR_CACHE_TTL_SECONDS = 60
MAX_ANALYSIS_INPUT_CHARS = 30000
_official_data_cache: tuple[float, dict[str, Any]] | None = None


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
    report_schema = """
        CREATE TABLE IF NOT EXISTS reports (
            id TEXT PRIMARY KEY,
            event TEXT NOT NULL,
            analysis_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """
    event_cases_schema = """
        CREATE TABLE IF NOT EXISTS event_cases (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            normalized_title TEXT NOT NULL,
            category TEXT NOT NULL,
            importance TEXT NOT NULL,
            status TEXT NOT NULL,
            latest_summary TEXT,
            first_seen_at TEXT NOT NULL,
            last_updated_at TEXT NOT NULL,
            source_count INTEGER NOT NULL,
            material_revision INTEGER NOT NULL
        )
    """
    event_updates_schema = """
        CREATE TABLE IF NOT EXISTS event_updates (
            source_id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL,
            headline TEXT NOT NULL,
            summary TEXT,
            source TEXT NOT NULL,
            url TEXT NOT NULL,
            source_type TEXT NOT NULL,
            verification_status TEXT NOT NULL,
            published_at TEXT,
            retrieved_at TEXT NOT NULL,
            material_update INTEGER NOT NULL,
            material_reason TEXT,
            FOREIGN KEY (event_id) REFERENCES event_cases(id)
        )
    """
    if database_url:
        import psycopg

        with psycopg.connect(database_url) as connection:
            connection.execute(report_schema)
            connection.execute(event_cases_schema)
            connection.execute(event_updates_schema)
        return
    if database_path is None:
        raise RuntimeError("No database location is configured.")
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path) as connection:
        connection.execute(report_schema)
        connection.execute(event_cases_schema)
        connection.execute(event_updates_schema)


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


def _event_analysis_history(
    connection: DatabaseConnection,
    event_id: str,
    limit: int = 100,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT id, event, analysis_json, created_at FROM reports "
        "ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    history = []
    for row in rows:
        report = _report_from_row(row)
        if report["analysis"].get("event_id") == event_id:
            history.append(report)
    return history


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


async def _official_snapshot() -> dict[str, Any]:
    global _official_data_cache
    cached = _official_data_cache
    if cached:
        cache_ttl = (
            OFFICIAL_DATA_CACHE_TTL_SECONDS
            if cached[1].get("status") in ("live", "delayed", "stale")
            else OFFICIAL_DATA_ERROR_CACHE_TTL_SECONDS
        )
        if time.monotonic() - cached[0] < cache_ttl:
            return copy.deepcopy(cached[1])

    bls_data, bea_data, fed_data, fomc_data, cftc_data = await asyncio.gather(
        _capture_feed(fetch_bls_economic_data(), "Bureau of Labor Statistics", "indicators"),
        _capture_feed(fetch_bea_economic_data(), "Bureau of Economic Analysis", "indicators"),
        _capture_feed(fetch_federal_reserve_updates(), "Federal Reserve", "articles"),
        _capture_feed(fetch_fomc_meetings(), "Federal Reserve", "events"),
        _capture_feed(fetch_cftc_gold_positioning(), "Commodity Futures Trading Commission", "positioning"),
    )
    indicators = bls_data.get("indicators", []) + bea_data.get("indicators", [])
    statuses = (
        bls_data.get("status"), bea_data.get("status"), fed_data.get("status"),
        fomc_data.get("status"), cftc_data.get("status"),
    )
    result = {
        "bls": bls_data,
        "bea": bea_data,
        "federal_reserve": fed_data,
        "fomc": fomc_data,
        "cftc": cftc_data,
        "indicators": indicators,
        "status": (
            "live" if "live" in statuses
            else "delayed" if "delayed" in statuses
            else "stale" if "stale" in statuses
            else "unavailable"
        ),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    _official_data_cache = (time.monotonic(), copy.deepcopy(result))
    return result


def _article_timestamp(article: dict[str, Any]) -> str:
    value = article.get("published_at") or article.get("retrieved_at")
    return str(value or datetime.now(timezone.utc).isoformat())


def _analysis_excerpt(value: Any, limit: int = 500) -> str | None:
    if value is None:
        return None
    return str(value)[:limit]


def _upsert_developments(
    connection: DatabaseConnection,
    articles: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc).isoformat()
    recent_cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    existing_rows = connection.execute(
        "SELECT id, title, category, importance, status, material_revision, source_count "
        "FROM event_cases WHERE last_updated_at >= ? "
        "ORDER BY last_updated_at DESC LIMIT 250",
        (recent_cutoff,),
    ).fetchall()
    existing = [dict(row) for row in existing_rows]
    importance_rank = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
    material_terms = (
        "announces", "statement", "confirms", "confirmed", "denies", "denial",
        "sanction", "ceasefire", "escalat", "de-escalat", "revised", "resolution",
        "rate decision", "emergency", "halted", "disruption", "strike", "attack",
        "agreement", "deployment", "pause",
    )

    for article in articles:
        headline = str(article.get("headline") or "").strip()
        url = str(article.get("url") or "").strip()
        if not headline or not url:
            continue
        published_at = article.get("published_at")
        if published_at:
            try:
                published_time = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
                if published_time.tzinfo is None:
                    published_time = published_time.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - published_time > timedelta(days=14):
                    continue
            except ValueError:
                continue
        source_id = str(article.get("source_id") or url)
        classification = classify_event(article)
        if classification["category"] == "other":
            continue
        matched = next(
            (
                item for item in existing
                if item["category"] == classification["category"]
                and headline_similarity(headline, item["title"]) >= 0.6
            ),
            None,
        )
        is_new_event = matched is None
        event_id = str(matched["id"]) if matched else event_identifier(headline, _article_timestamp(article))
        title = str(matched["title"]) if matched else headline
        normalized_title = normalize_headline(title)
        if is_new_event:
            connection.execute(
                "INSERT INTO event_cases "
                "(id, title, normalized_title, category, importance, status, latest_summary, "
                "first_seen_at, last_updated_at, source_count, material_revision) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0) "
                "ON CONFLICT(id) DO NOTHING",
                (
                    event_id, title, normalized_title, classification["category"],
                    classification["importance"], classification["status"],
                    article.get("summary"), _article_timestamp(article), now,
                ),
            )
        prior_official = connection.execute(
            "SELECT headline, summary FROM event_updates "
            "WHERE event_id = ? AND source_type = 'official' "
            "ORDER BY retrieved_at DESC LIMIT 1",
            (event_id,),
        ).fetchone()
        material_update = is_new_event and classification["source_type"] == "official"
        material_reason = (
            "Initial update from an official publisher."
            if material_update else None
        )
        if classification["source_type"] == "official" and prior_official is None and not is_new_event:
            material_update = True
            material_reason = "An official publisher has added information to this event."
        elif classification["source_type"] == "official" and prior_official is not None:
            update_text = f"{headline} {article.get('summary') or ''}".casefold()
            prior_text = f"{prior_official['headline']} {prior_official['summary'] or ''}".casefold()
            has_material_marker = any(term in update_text for term in material_terms)
            materially_different = headline_similarity(update_text, prior_text) < 0.9
            material_update = has_material_marker and materially_different
            if material_update:
                material_reason = "The official update contains new policy, confirmation or escalation language."
        cursor = connection.execute(
            "INSERT INTO event_updates "
            "(source_id, event_id, headline, summary, source, url, source_type, "
            "verification_status, published_at, retrieved_at, material_update, material_reason) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(source_id) DO NOTHING",
            (
                source_id, event_id, headline, article.get("summary"),
                str(article.get("source") or "Unknown source"), url,
                classification["source_type"], classification["verification_status"],
                article.get("published_at"), str(article.get("retrieved_at") or now),
                int(material_update), material_reason,
            ),
        )
        if cursor.rowcount <= 0:
            continue

        old_importance = matched.get("importance", "unknown") if matched else "unknown"
        importance = max(
            (old_importance, classification["importance"]),
            key=lambda value: importance_rank.get(value, 0),
        )
        status = "official_update" if classification["source_type"] == "official" else (
            matched.get("status", classification["status"]) if matched else classification["status"]
        )
        connection.execute(
            "UPDATE event_cases SET importance = ?, status = ?, latest_summary = ?, "
            "last_updated_at = ?, source_count = source_count + 1, "
            "material_revision = material_revision + ? WHERE id = ?",
            (
                importance, status, article.get("summary"), now,
                int(material_update), event_id,
            ),
        )
        if matched:
            matched["importance"] = importance
            matched["status"] = status
            matched["source_count"] = int(matched["source_count"]) + 1
            matched["material_revision"] = int(matched["material_revision"]) + int(material_update)
        else:
            existing.insert(0, {
                "id": event_id,
                "title": title,
                "category": classification["category"],
                "importance": importance,
                "status": status,
                "source_count": 1,
                "material_revision": int(material_update),
            })

    connection.commit()
    return _list_developments(connection, 20)


def _list_developments(connection: DatabaseConnection, limit: int) -> list[dict[str, Any]]:
    recent_cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    rows = connection.execute(
        "SELECT id, title, category, importance, status, latest_summary, first_seen_at, "
        "last_updated_at, source_count, material_revision FROM event_cases "
        "WHERE last_updated_at >= ? ORDER BY last_updated_at DESC LIMIT ?",
        (recent_cutoff, limit),
    ).fetchall()
    developments = []
    for row in rows:
        item = dict(row)
        current_classification = classify_event({
            "headline": item["title"],
            "summary": item["latest_summary"],
            "source_type": "official",
        })
        if (
            item["category"] != current_classification["category"]
            or item["importance"] != current_classification["importance"]
        ):
            item["category"] = current_classification["category"]
            item["importance"] = current_classification["importance"]
            connection.execute(
                "UPDATE event_cases SET category = ?, importance = ? WHERE id = ?",
                (item["category"], item["importance"], item["id"]),
            )
        if item["category"] == "other":
            continue
        latest_update = connection.execute(
            "SELECT material_update FROM event_updates WHERE event_id = ? "
            "ORDER BY retrieved_at DESC LIMIT 1",
            (item["id"],),
        ).fetchone()
        item["material_update"] = bool(latest_update["material_update"]) if latest_update else False
        developments.append(item)
    connection.commit()
    return developments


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
            "fallback_provider": "ollama",
            "fallback_model": os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
            "fallback_enabled": True,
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
        (quotes, calendar_data, news_data, yields_data), official_data = await asyncio.gather(
            _provider_snapshot(),
            _official_snapshot(),
        )
        calendar_events = calendar_data.get("events", [])
        selected_event = next(
            (event for event in calendar_events
             if payload.event and event["event"].casefold() == payload.event.casefold()),
            None,
        )
        if payload.event and selected_event is None:
            focus = payload.event.casefold()
            if "fomc" in focus or "federal open market committee" in focus:
                meeting = next(
                    (
                        item for item in official_data.get("fomc", {}).get("events", [])
                        if item.get("status") == "scheduled"
                        and item.get("date", "") >= datetime.now(timezone.utc).date().isoformat()
                    ),
                    None,
                )
                if meeting:
                    selected_event = {
                        **meeting,
                        "id": event_identifier(meeting["event"], meeting.get("date")),
                    }
        if payload.event and selected_event is None:
            selected_event = {
                "event": payload.event,
                "status": "unverified_user_focus",
                "source_type": "user_input",
                "verification_status": "not_matched_to_provider_calendar",
            }
        development_items = _upsert_developments(
            connection,
            list(official_data.get("federal_reserve", {}).get("articles", []))
            + list(news_data.get("articles", [])),
        )
        live_quotes = [
            {key: quote.get(key) for key in (
                "symbol", "provider_symbol", "value", "change", "change_percent", "timestamp", "provider"
            )}
            for quote in quotes.get("quotes", []) if quote.get("value") is not None
        ]
        live_yields = [
            {key: item.get(key) for key in (
                "series", "series_id", "value", "change", "unit", "frequency", "timestamp",
                "previous_timestamp", "provider", "source_type", "source_url",
                "verification_status", "retrieved_at",
            )}
            for item in yields_data.get("indicators", []) if item.get("value") is not None
        ]
        usable_news = [
            {
                "headline": _analysis_excerpt(article.get("headline"), 300),
                "summary": _analysis_excerpt(article.get("summary"), 500),
                "source": article.get("source"),
                "url": article.get("url"),
                "published_at": article.get("published_at"),
                "source_type": "secondary",
                "verification_status": "unverified",
            }
            for article in news_data.get("articles", [])[:6]
        ]
        analysis_calendar_events = [
            {
                key: event.get(key)
                for key in (
                    "id", "event", "country", "date", "actual", "forecast", "previous",
                    "impact", "source", "source_type", "source_url", "retrieved_at",
                )
            }
            for event in calendar_events[:12]
        ]
        analysis_developments = [
            {
                key: _analysis_excerpt(item.get(key), 500) if key == "latest_summary" else item.get(key)
                for key in (
                    "id", "title", "category", "importance", "status", "latest_summary",
                    "last_updated_at", "source_count", "material_revision", "material_update",
                )
            }
            for item in development_items[:8]
        ]
        today_text = datetime.now(timezone.utc).date().isoformat()
        upcoming_fomc = [
            {
                key: meeting.get(key)
                for key in ("event", "meeting_start", "meeting_end", "date", "status", "source_url")
            }
            for meeting in official_data.get("fomc", {}).get("events", [])
            if meeting.get("status") == "scheduled" and meeting.get("date", "") >= today_text
        ][:4]
        official_indicators = [
            {
                key: item.get(key)
                for key in (
                    "key", "indicator", "series_id", "value", "unit", "frequency", "reference_period",
                    "previous_period_value", "previous_reference_period", "provider", "source_type",
                    "verification_status", "status",
                )
            }
            for item in official_data.get("indicators", [])
        ]
        cftc_positioning = official_data.get("cftc", {}).get("positioning")
        if cftc_positioning:
            cftc_positioning = {
                key: cftc_positioning.get(key)
                for key in (
                    "report_date", "previous_report_date", "open_interest",
                    "managed_money_long", "managed_money_short", "managed_money_net",
                    "previous_managed_money_net", "change_in_managed_money_net",
                    "provider", "source_type", "verification_status", "status",
                )
            }
        analysis_selected_event = (
            {
                key: selected_event.get(key)
                for key in (
                    "id", "event", "country", "date", "actual", "forecast", "previous",
                    "impact", "status", "source_type", "verification_status", "source_url",
                )
                if key in selected_event
            }
            if selected_event else None
        )
        provider_data = {
            "selected_event": analysis_selected_event,
            "calendar_events": analysis_calendar_events,
            "market_quotes": live_quotes,
            "treasury_yields": live_yields,
            "market_news": usable_news,
            "event_developments": analysis_developments,
            "fomc_meetings": upcoming_fomc,
            "cftc_gold_positioning": cftc_positioning,
            "official_economic_data": official_indicators,
            "provider_status": {
                "market": quotes.get("data_status", "unavailable"),
                "calendar": calendar_data.get("status", "unavailable"),
                "news": news_data.get("status", "unavailable"),
                "yields": yields_data.get("status", "unavailable"),
                "bls": official_data.get("bls", {}).get("status", "unavailable"),
                "bea": official_data.get("bea", {}).get("status", "unavailable"),
                "federal_reserve": official_data.get("federal_reserve", {}).get("status", "unavailable"),
                "cftc": official_data.get("cftc", {}).get("status", "unavailable"),
            },
        }
        input_size = len(json.dumps(provider_data, ensure_ascii=True))
        if input_size > MAX_ANALYSIS_INPUT_CHARS:
            raise HTTPException(
                413,
                f"Provider analysis input exceeds the safe size limit ({MAX_ANALYSIS_INPUT_CHARS} characters).",
            )
        has_real_data = bool(
            (selected_event and selected_event.get("source_type") != "user_input")
            or live_quotes
            or live_yields
            or usable_news
            or official_data.get("cftc", {}).get("positioning")
            or any(item.get("value") is not None for item in official_data.get("indicators", []))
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
            provider_status = getattr(exc, "status_code", None)
            provider_detail = f"{type(exc).__name__}"
            if provider_status is not None:
                provider_detail += f", HTTP {provider_status}"
            raise HTTPException(
                502,
                f"Groq analysis failed ({provider_detail}); check the configured model and provider availability.",
            ) from exc

        sources = []
        for name, url, state, source_type in (
            ("Twelve Data", "https://twelvedata.com/", quotes, "secondary"),
            ("Financial Modeling Prep", "https://financialmodelingprep.com/", calendar_data, "secondary"),
            ("Finnhub", "https://finnhub.io/", news_data, "secondary"),
            ("FRED", "https://fred.stlouisfed.org/", yields_data, "official"),
            ("BLS", "https://www.bls.gov/", official_data.get("bls", {}), "official"),
            ("BEA", "https://www.bea.gov/", official_data.get("bea", {}), "official"),
            ("Federal Reserve", "https://www.federalreserve.gov/", official_data.get("federal_reserve", {}), "official"),
            ("CFTC", "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm",
             official_data.get("cftc", {}), "official"),
        ):
            status = state.get("status", state.get("data_status", "unavailable"))
            if status in ("live", "delayed", "stale"):
                sources.append({
                    "provider": name,
                    "url": url,
                    "source_type": source_type,
                    "status": status,
                    "retrieved_at": state.get("retrieved_at"),
                })
        event_name = payload.event or "Current US macro conditions"
        matching_development = next(
            (
                item for item in development_items
                if payload.event
                and headline_similarity(payload.event, item["title"]) >= 0.6
            ),
            None,
        )
        selected_is_user_focus = bool(
            selected_event and selected_event.get("source_type") == "user_input"
        )
        if not payload.event:
            event_category = "other"
            event_status = "none"
            event_importance = "low"
        elif matching_development:
            event_category = matching_development["category"]
            event_status = (
                "confirmed" if matching_development["status"] == "official_update"
                else "unverified"
            )
            event_importance = matching_development["importance"]
            if event_importance not in ("low", "medium", "high", "critical"):
                event_importance = "low"
        else:
            event_category = classify_event({
                "headline": event_name,
                "source_type": selected_event.get("source_type") if selected_event else "user_input",
            })["category"]
            event_importance = (
                "high" if selected_event and selected_event.get("impact") == "high"
                else "medium" if selected_event and selected_event.get("impact") == "medium"
                else "high" if selected_event and selected_event.get("source_type") == "official"
                else "low"
            )
            event_status = "unverified"
            if selected_event and selected_event.get("date") and selected_event.get("actual") is None:
                try:
                    scheduled_date = datetime.fromisoformat(
                        str(selected_event["date"]).replace("Z", "+00:00")
                    )
                    if scheduled_date.tzinfo is None:
                        scheduled_date = scheduled_date.replace(tzinfo=timezone.utc)
                    if scheduled_date >= datetime.now(timezone.utc):
                        event_status = "scheduled"
                except ValueError:
                    pass
        analysis_timestamp = datetime.now(timezone.utc).isoformat()
        event_id = (
            matching_development["id"] if matching_development
            else str(selected_event.get("id")) if selected_event and selected_event.get("id")
            else event_identifier(event_name, selected_event.get("date") if selected_event else None)
        )
        provider_status = provider_data["provider_status"]
        missing_data = [
            label for key, label in (
                ("market", "Market prices"),
                ("calendar", "Economic calendar"),
                ("news", "Secondary news feed"),
                ("yields", "Treasury yields"),
                ("bls", "BLS observations"),
                ("bea", "BEA observations"),
                ("federal_reserve", "Federal Reserve updates"),
                ("cftc", "CFTC gold positioning"),
            )
            if provider_status.get(key) == "unavailable"
        ]
        stale_sources = [
            key for key, status in provider_status.items() if status == "stale"
        ]
        quality_warnings = []
        if selected_is_user_focus:
            quality_warnings.append("The requested event was not matched to a provider calendar and remains unverified.")
        if selected_event and selected_event.get("source_type") != "official":
            quality_warnings.append(
                "The selected calendar event is from a secondary provider; its actual, forecast and previous values are attributed but not independently verified."
            )
        elif calendar_data.get("status") == "live":
            quality_warnings.append(
                "Calendar actual, forecast and previous values come from a secondary provider and are not independently verified."
            )
        if stale_sources:
            quality_warnings.append(
                f"Historical observations are stale: {', '.join(stale_sources)}."
            )
        if any(article.get("source_type") != "official" for article in news_data.get("articles", [])):
            quality_warnings.append("Secondary headlines are discovery signals, not independently verified facts.")
        data_quality_status = (
            "stale" if stale_sources
            else "partial" if missing_data or selected_is_user_focus
            else "verified"
        )
        result["event_id"] = event_id
        result["event_title"] = event_name
        result["event_category"] = event_category
        result["event_status"] = event_status
        result["event_importance"] = event_importance
        result["is_new_update"] = bool(matching_development and matching_development["material_update"])
        result["last_updated"] = analysis_timestamp
        result["sources"] = sources
        result["data_quality"] = {
            "status": data_quality_status,
            "missing_data": missing_data,
            "warnings": quality_warnings,
        }
        prior_versions = _event_analysis_history(connection, event_id)
        prior_analysis = prior_versions[0]["analysis"] if prior_versions else None
        changed_biases = []
        prior_directions = {}
        if prior_analysis:
            for label, direction in (
                ("usd", result["usd_bias"]["direction"]),
                ("gold", result["gold_bias"]["direction"]),
            ):
                previous_direction = (
                    prior_analysis.get(f"{label}_bias", {}).get("direction")
                    or prior_analysis.get(f"{label}_direction")
                )
                prior_directions[label] = previous_direction
                if previous_direction and previous_direction != direction:
                    changed_biases.append(label)
        result["analysis_version"] = len(prior_versions) + 1
        result["bias_change"] = {
            "changed": bool(changed_biases),
            "from": prior_directions,
            "to": {
                "usd": result["usd_bias"]["direction"],
                "gold": result["gold_bias"]["direction"],
            },
            "reason": (
                "; ".join(result.get("what_changed", []))
                if changed_biases and result.get("what_changed")
                else "No directional change from the previous report."
                if not changed_biases and prior_analysis
                else "Initial analysis version for this event."
                if not prior_analysis
                else "The model did not identify specific new evidence for the bias change."
            ),
        }
        analysis_data_status = (
            "live" if any(source["status"] == "live" for source in sources)
            else "delayed" if any(source["status"] == "delayed" for source in sources)
            else "stale"
        )
        analysis = {
            **result,
            "id": str(uuid4()),
            "event": event_name,
            "analysis_timestamp": analysis_timestamp,
            "data_status": analysis_data_status,
            "sources": sources,
            "source_snapshot": {
                "market_quotes": live_quotes,
                "treasury_yields": live_yields,
                "calendar_events": calendar_events[:20],
                "news_references": [
                    {key: article.get(key) for key in ("headline", "source", "url", "published_at")}
                    for article in news_data.get("articles", [])[:10]
                ],
                "official_economic_data": official_data.get("indicators", []),
                "federal_reserve_updates": official_data.get("federal_reserve", {}).get("articles", []),
                "fomc_meetings": official_data.get("fomc", {}).get("events", []),
                "cftc_gold_positioning": official_data.get("cftc", {}).get("positioning"),
                "event_developments": development_items[:20],
                "provider_status": provider_data["provider_status"],
            },
            "model": model,
            "prompt_version": "fundamental-analysis-v2",
        }
        _store_report(connection, event_name, analysis)
        return analysis

    @app.get("/api/dashboard")
    async def dashboard(connection: DatabaseConnection = Depends(_get_database)):
        (quotes, calendar_data, news_data, yields_data), official_data = await asyncio.gather(
            _provider_snapshot(),
            _official_snapshot(),
        )
        development_items = _upsert_developments(
            connection,
            list(official_data.get("federal_reserve", {}).get("articles", []))
            + list(news_data.get("articles", [])),
        )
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
            "official_economic_data": official_data,
            "fomc_meetings": official_data.get("fomc", {}).get("events", []),
            "cftc_gold_positioning": official_data.get("cftc", {}).get("positioning"),
            "latest_developments": development_items[:8],
            "next_high_impact_event": next(
                (event for _, event in upcoming_events if event.get("impact") == "high"), None
            ),
            "latest_news": news_data.get("articles", [])[:5],
            "news_retrieved_at": news_data.get("retrieved_at"),
            "federal_reserve_retrieved_at": official_data.get("federal_reserve", {}).get("retrieved_at"),
            "latest_analysis": _report_from_row(latest) if latest else None,
            "providers": {
                "market": quotes.get("data_status", "unavailable"),
                "calendar": calendar_data.get("status", "unavailable"),
                "news": news_data.get("status", "unavailable"),
                "yields": yields_data.get("status", "unavailable"),
                "bls": official_data.get("bls", {}).get("status", "unavailable"),
                "bea": official_data.get("bea", {}).get("status", "unavailable"),
                "federal_reserve": official_data.get("federal_reserve", {}).get("status", "unavailable"),
                "cftc": official_data.get("cftc", {}).get("status", "unavailable"),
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

    @app.get("/api/official-data")
    async def official_data():
        return await _official_snapshot()

    @app.get("/api/developments")
    async def developments(
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ):
        news_data, federal_data = await asyncio.gather(
            _capture_feed(fetch_news(), "Finnhub", "articles"),
            _capture_feed(fetch_federal_reserve_updates(), "Federal Reserve", "articles"),
        )
        articles = (
            list(federal_data.get("articles", []))
            + list(news_data.get("articles", []))
        )
        items = _upsert_developments(connection, articles)
        states = (news_data.get("status", "unavailable"), federal_data.get("status", "unavailable"))
        status = (
            "live" if all(state == "live" for state in states) and articles
            else "partial" if articles or "live" in states
            else "unavailable"
        )
        return {
            "developments": items[:limit],
            "status": status,
            "providers": {
                "finnhub": news_data.get("status", "unavailable"),
                "federal_reserve": federal_data.get("status", "unavailable"),
            },
            "provider_messages": {
                name: state.get("message")
                for name, state in (("finnhub", news_data), ("federal_reserve", federal_data))
                if state.get("message")
            },
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/api/developments/{development_id}")
    def development_detail(
        development_id: str,
        connection: Annotated[DatabaseConnection, Depends(_get_database)],
    ):
        row = connection.execute(
            "SELECT id, title, normalized_title, category, importance, status, latest_summary, "
            "first_seen_at, last_updated_at, source_count, material_revision "
            "FROM event_cases WHERE id = ?",
            (development_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(HTTP_404_NOT_FOUND, f"Development '{development_id}' was not found.")
        development = dict(row)
        updates = connection.execute(
            "SELECT headline, summary, source, url, source_type, verification_status, "
            "published_at, retrieved_at, material_update, material_reason "
            "FROM event_updates WHERE event_id = ? "
            "ORDER BY COALESCE(published_at, retrieved_at) ASC",
            (development_id,),
        ).fetchall()
        development["updates"] = [
            {**dict(update), "material_update": bool(update["material_update"])}
            for update in updates
        ]
        return development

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

    @app.get("/api/analysis/event-history/{event_id}")
    def get_event_analysis_history(
        event_id: str,
        connection: DatabaseConnection = Depends(_get_database),
    ):
        return {
            "event_id": event_id,
            "analyses": _event_analysis_history(connection, event_id),
        }

    return app


app = create_app()
