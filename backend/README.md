# AI Fundamentals API

FastAPI backend for the AI Fundamentals MVP. It retrieves provider data on request, labels unavailable/delayed feeds, generates structured analysis from returned data using Groq with a local Ollama fallback, and persists analysis history. It never substitutes example values for a missing feed.

## Run locally

From this directory:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000 --reload
```

The API is at `http://127.0.0.1:8000`; endpoint documentation is at `http://127.0.0.1:8000/docs`. Run the static frontend from the project root with `python -m http.server 4173 --bind 127.0.0.1`, then open `http://127.0.0.1:4173`.

## Provider configuration

Set credentials in the ignored `backend/.env` file. `.env.example` lists supported variables. Never put API keys in the frontend or commit `.env`.

| Environment variable | Provider/use |
| --- | --- |
| `TWELVEDATA_API_KEY` | Twelve Data quotes and candles |
| `TWELVEDATA_DATA_STATUS` | `delayed` by default; set `live` only when your account provides real-time entitlement |
| `FMP_API_KEY` | Financial Modeling Prep US economic calendar |
| `FINNHUB_API_KEY` | Finnhub market news |
| `FRED_API_KEY` | FRED 10-year and 2-year Treasury yields |
| `BLS_API_KEY` | Optional BLS registration key; public API requests work without one |
| `BLS_STALE_AFTER_DAYS` | Mark monthly BLS observations stale after this many days (default `90`) |
| `BEA_API_KEY` | Bureau of Economic Analysis NIPA data (required) |
| `BEA_QUARTERLY_STALE_AFTER_DAYS` | Staleness threshold for quarterly BEA series (default `180`) |
| `FRED_STALE_AFTER_DAYS` | Staleness threshold for daily FRED series (default `7`) |
| `CFTC_STALE_AFTER_DAYS` | Staleness threshold for the weekly CFTC gold positioning report (default `14`) |
| `GROQ_API_KEY` | Groq structured fundamental analysis |
| `GROQ_MODEL` | Groq model; defaults to `openai/gpt-oss-20b` |
| `OLLAMA_BASE_URL` | Local Ollama API; defaults to `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Ollama fallback model; defaults to `qwen2.5:7b` |

Set `TWELVEDATA_XAUUSD_SYMBOL`, `TWELVEDATA_DXY_SYMBOL`, or `TWELVEDATA_EURUSD_SYMBOL` if your Twelve Data plan uses different symbol names. Provider plan limits, exchange coverage, licensing, and timestamps determine whether values are real-time or delayed. FRED Treasury yields are daily observations and are labelled delayed.

The dashboard reports each feed's state and retrieval time. BLS observations include CPI, payrolls, unemployment and wages; BEA observations include quarterly PCE price indexes and real GDP growth. The Federal Reserve RSS feed provides official updates, and its FOMC calendar is parsed for meeting date ranges and statement links. Meeting times are not supplied by that calendar parser, so the UI labels dates as date-only. CFTC gold managed-money positioning uses the official disaggregated futures-only public dataset; it includes report dates, not a publication timestamp, so `published_at` remains null and that limitation is returned explicitly.

These official feeds and observations retain source links and are cached in memory for 15 minutes when available (provider errors are cached for one minute). Freshness thresholds are configurable; stale observations remain visible but are treated as historical. Missing credentials or provider errors produce unavailable states; analysis is blocked when no usable provider data is available. Groq receives structured provider data and produces separate USD and Gold bias objects with horizons, confidence, evidence, confirmation/invalidation conditions, scenarios and data-quality warnings. Legacy flat direction fields remain in the API for existing clients.

`GET /api/developments` groups recent official and secondary headlines into event cases using deterministic category keywords and title similarity; event detail includes the persisted source timeline at `GET /api/developments/{development_id}`. Secondary reports remain labelled unverified. A new official source can flag a material update; subsequent official updates require a change marker and title difference. This is a conservative heuristic, not semantic verification. The dashboard shows recent developments, material-update labels and an expandable source timeline. Events older than 14 days are excluded from the breaking panel but remain in storage. The system does not automatically spend a Groq request when a new update arrives; generate a new analysis to record the revised assessment.

Groq is the primary analysis model. If its request fails or its response does not satisfy the analysis schema, the backend tries Ollama at `OLLAMA_BASE_URL`. Ollama must be running and the configured model must already be installed; for the default model, run `ollama pull qwen2.5:7b`. Both providers use the same validated analysis contract. If both fail, the API reports both failure reasons without exposing credentials. `GET /api/llm/status` reports the primary and fallback model configuration.

Generated reports preserve provider snapshots, data-quality warnings, bias versions and direction-change reasons. `GET /api/analysis/event-history/{event_id}` returns prior reports for that stable event identifier. User-entered event names that do not match a provider calendar are permitted as a focus, but are explicitly marked unverified and do not count as provider data.

## Database

Set `DATABASE_URL` to a PostgreSQL connection string to persist reports in PostgreSQL, for example `postgresql://user:password@localhost:5432/ai_fundamentals`. If it is unset, local development uses SQLite at `ATLAS_DATABASE_PATH` (default `backend/atlas.sqlite3`). The PostgreSQL driver is included in requirements.

The frontend origin `http://127.0.0.1:4173` is allowed by default. Change the comma-separated `ATLAS_CORS_ORIGINS` value for another local origin.

## API routes

- `GET /health`, `GET /api/provider-status`, `GET /api/official-data`
- `GET /api/dashboard`, `GET /api/market/quotes`, `GET /api/market/candles`
- `GET /api/developments`, `GET /api/developments/{development_id}`
- `GET /api/calendar`, `GET /api/events/{event_id}`, `GET /api/nfp/latest`
- `GET /api/news`, `GET /api/macro`
- `POST /api/analysis/generate`
- `GET /api/llm/status`, `POST /api/analysis/groq` (prompt testing)
- `GET /api/reports`, `GET /api/analysis/{analysis_id}`, `GET /api/analysis/event-history/{event_id}`
- Existing deterministic/user-supplied analysis routes remain available for API compatibility.

## Tests

From this directory:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

Most provider responses are mocked in tests; the live-source smoke tests used during development are separate and do not run as part of the test suite.

## Security scope

This MVP has no authentication or multi-user access controls. It binds to loopback in the run command above; do not expose it to a network or use it for production or sensitive user data.
