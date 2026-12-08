# AI Fundamentals API

FastAPI backend for the AI Fundamentals MVP. It retrieves provider data on request, labels unavailable/delayed feeds, generates structured Groq analysis from returned data, and persists analysis history. It never substitutes example values for a missing feed.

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
| `GROQ_API_KEY` | Groq structured fundamental analysis |
| `GROQ_MODEL` | Groq model; defaults to `openai/gpt-oss-20b` |

Set `TWELVEDATA_XAUUSD_SYMBOL`, `TWELVEDATA_DXY_SYMBOL`, or `TWELVEDATA_EURUSD_SYMBOL` if your Twelve Data plan uses different symbol names. Provider plan limits, exchange coverage, licensing, and timestamps determine whether values are real-time or delayed. FRED Treasury yields are daily observations and are labelled delayed.

The dashboard reports each feed's state and retrieval time. Missing credentials or provider errors produce unavailable states; analysis is blocked when no usable provider data is available. Groq receives the provider data used for the requested analysis. Generated reports include provider/model metadata and are saved to history.

## Database

Set `DATABASE_URL` to a PostgreSQL connection string to persist reports in PostgreSQL, for example `postgresql://user:password@localhost:5432/ai_fundamentals`. If it is unset, local development uses SQLite at `ATLAS_DATABASE_PATH` (default `backend/atlas.sqlite3`). The PostgreSQL driver is included in requirements.

The frontend origin `http://127.0.0.1:4173` is allowed by default. Change the comma-separated `ATLAS_CORS_ORIGINS` value for another local origin.

## API routes

- `GET /health`, `GET /api/provider-status`
- `GET /api/dashboard`, `GET /api/market/quotes`, `GET /api/market/candles`
- `GET /api/calendar`, `GET /api/events/{event_id}`, `GET /api/nfp/latest`
- `GET /api/news`, `GET /api/macro`
- `POST /api/analysis/generate`
- `GET /api/llm/status`, `POST /api/analysis/groq` (prompt testing)
- `GET /api/reports`, `GET /api/analysis/{analysis_id}`
- Existing deterministic/user-supplied analysis routes remain available for API compatibility.

## Tests

From this directory:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

Provider responses are mocked in tests; no API keys or external calls are required.

## Security scope

This MVP has no authentication or multi-user access controls. It binds to loopback in the run command above; do not expose it to a network or use it for production or sensitive user data.
