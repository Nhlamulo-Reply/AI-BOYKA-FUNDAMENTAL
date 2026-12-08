# AI Market Analysis Website

## Product Requirements and Technical Blueprint

**Project type:** AI-powered Forex and macroeconomic analysis platform\
**Primary market:** XAUUSD (Gold) and USD-related instruments\
**Initial focus:** NFP, CPI, FOMC, employment data, Federal Reserve
expectations, DXY, Treasury yields, and liquidity-based technical
analysis\
**Document status:** Initial product specification

------------------------------------------------------------------------

## 1. Product Vision

Build a web application that analyses the economic, fundamental,
sentiment, and technical factors influencing financial markets, then
produces a transparent, evidence-based directional assessment.

The platform should help a trader answer:

1.  What economic event is approaching or has just been released?
2.  What data feeds into that event?
3.  Did the actual result beat or miss expectations?
4.  Is the USD strengthening or weakening?
5.  What is the likely directional impact on Gold (XAUUSD)?
6.  What evidence supports or contradicts that bias?
7.  What price action would confirm or invalidate the bias?
8.  What scenarios should the trader prepare for?

The platform is an analysis and decision-support tool. It must not
present predictions as certainties or execute trades automatically in
its initial version.

### Core product principle

**Fundamental bias + market reaction + technical confirmation =
actionable analysis.**

A bullish or bearish macro reading alone must never be treated as an
entry signal.

------------------------------------------------------------------------

## 2. Target Users

-   Forex traders who analyse Gold and USD pairs.
-   Intraday and news traders who prepare for high-impact economic
    releases.
-   Traders who use market structure, liquidity sweeps, BOS/CHOCH,
    supply and demand, and order blocks.
-   Traders who want AI to consolidate economic information into one
    structured analysis.

### Initial user profile

The first release should be optimised for a trader focused on XAUUSD,
using M1, M5, M15, H1, and H4 charts. The platform should support
additional instruments and timeframes through configuration.

------------------------------------------------------------------------

## 3. Main Application Modules

### 3.1 Market Overview Dashboard

Provide a single view of the current market environment.

**Instruments and indicators** - XAUUSD - DXY / US Dollar Index -
EURUSD - USDJPY - US 2-year Treasury yield - US 10-year Treasury yield -
US real yields, where a reliable feed is available - VIX or another
market-risk indicator, where licensed data is available

**Dashboard information** - Latest available price - Percentage change -
Session high and low - Daily range - Market session - Data timestamp and
provider - Data status: live, delayed, stale, or unavailable

**Important:** Never label a price as live unless the connected provider
confirms that it is live. Display delayed-data warnings clearly.

### 3.2 Economic Calendar

Create a searchable economic calendar with filters for: - Country and
currency - Date and time - Impact level - Event category - Upcoming,
released, and revised events

Each event should show: - Event name - Previous value - Consensus
forecast - Actual result - Previous value revision - Release time in the
user's timezone - Source/provider - Release status

Use clear visual states: - Upcoming - Released - Actual better than
forecast - Actual worse than forecast - Mixed / ambiguous - Revised

Allow users to open an event and generate an AI analysis.

### 3.3 NFP Intelligence Centre

This is the first major specialist module.

The NFP analysis must not rely on the headline payroll number alone. It
should evaluate the wider labour-market picture and explain how each
input affects the likely Federal Reserve reaction.

#### A. Leading indicators that feed into NFP

Collect and analyse the following where available:

  -----------------------------------------------------------------------
  Indicator                           What the AI should evaluate
  ----------------------------------- -----------------------------------
  ADP Employment Change               Private-sector hiring momentum;
                                      compare actual with forecast and
                                      previous

  Initial Jobless Claims              Weekly layoffs and labour-market
                                      resilience

  Continuing Jobless Claims           How easily unemployed people are
                                      finding new work

  JOLTS Job Openings                  Employer demand for workers

  JOLTS Quits Rate                    Worker confidence and labour-market
                                      tightness

  Challenger Job Cuts                 Announced layoffs; distinguish
                                      announcements from actual
                                      unemployment

  ISM Manufacturing Employment        Employment conditions in
                                      manufacturing

  ISM Services Employment             Employment conditions in services

  Regional Fed surveys                Employment components from relevant
                                      regional surveys

  Weekly payroll trackers             Directional evidence from
                                      alternative payroll datasets

  Government employment reports       Relevant public-sector employment
                                      developments
  -----------------------------------------------------------------------

For every indicator, show: - Latest actual - Previous reading -
Consensus, if available - Release date - Trend over recent periods -
Whether it supports stronger or weaker payroll growth - Reliability and
limitations - Direct source link

Do not treat ADP or any private dataset as an exact forecast of BLS NFP.
Explain differences in coverage and methodology.

#### B. NFP release components

The AI must evaluate the complete employment release:

1.  Nonfarm Payrolls (headline).
2.  Private payrolls, if published.
3.  Government payrolls, if published.
4.  Unemployment rate.
5.  Average Hourly Earnings month-over-month.
6.  Average Hourly Earnings year-over-year.
7.  Average Weekly Hours.
8.  Labour-force participation rate.
9.  Employment-population ratio.
10. Previous-month payroll revisions.
11. Sector-level job gains and losses.

The platform must identify contradictions. For example: - Weak payrolls
but falling unemployment. - Strong payrolls but slowing wages. - Weak
headline payrolls but positive revisions. - Falling unemployment caused
by a declining labour-force participation rate.

Never describe a release as uniformly bullish or bearish if the
components conflict.

#### C. NFP surprise calculations

For each numeric event:

-   Surprise = Actual - Forecast.
-   Percentage surprise may be shown where mathematically meaningful.
-   Compare actual with previous and revised previous values.
-   Identify whether the result is a positive or negative surprise.

The AI must understand that a result below the previous month can still
be positive for USD if it beats consensus.

#### D. NFP interpretation output

Generate a structured report:

-   Headline result.
-   Employment quality.
-   Wage pressure.
-   Unemployment interpretation.
-   Revisions.
-   Sector-level explanation.
-   Overall labour-market assessment.
-   Potential Federal Reserve implications.
-   USD directional implication.
-   Gold directional implication.
-   Contradictory evidence.
-   What would invalidate the assessment.

### 3.4 Other Macro Event Intelligence

After NFP, expand the same analysis engine to:

**Inflation** - CPI headline and core. - PCE headline and core. - PPI. -
Monthly and annual changes. - Shelter, services, energy, and goods
components where available.

**Federal Reserve** - FOMC decisions. - Federal funds target range. -
FOMC statement changes. - Dot plot. - Summary of Economic Projections. -
Press conference. - FOMC minutes. - FedWatch probabilities, with
provider and timestamp.

**Growth and consumption** - GDP. - Retail sales. - Personal income and
spending. - ISM manufacturing and services. - Consumer confidence and
sentiment.

**Other relevant releases** - PCE inflation expectations. - Treasury
auctions. - Trade balance. - Durable goods. - Housing data.

For each event, explain the transmission mechanism to USD, Treasury
yields, and Gold.

------------------------------------------------------------------------

## 4. AI Directional Bias Engine

The core AI engine combines fundamental data and market reaction into a
directional assessment.

### 4.1 Required output

Every analysis should return:

-   **USD bias:** Bullish, bearish, neutral, or mixed.
-   **XAUUSD bias:** Bullish, bearish, neutral, or mixed.
-   **Confidence:** Low, moderate, or high.
-   **Analysis timestamp.**
-   **Data freshness status.**
-   **Evidence supporting the bias.**
-   **Evidence against the bias.**
-   **Important upcoming events.**
-   **Confirmation conditions.**
-   **Invalidation conditions.**

Avoid unsupported numerical confidence percentages. If a percentage is
introduced later, it must be calibrated and tested against historical
outcomes.

### 4.2 Fundamental evidence categories

The engine should evaluate:

1.  Employment and labour-market momentum.
2.  Inflation and wage pressure.
3.  Federal Reserve policy expectations.
4.  US Treasury nominal yields.
5.  US real yields.
6.  DXY direction and structure.
7.  Risk sentiment and safe-haven demand.
8.  Relevant geopolitical or policy developments, only when supported by
    reliable sources.

### 4.3 Evidence weighting

Use configurable weights rather than hard-coded assumptions.

Suggested initial framework:

  Category                                     Initial weight
  ------------------------------------------ ----------------
  Actual economic release versus consensus                25%
  Inflation and wage implications                         15%
  Federal Reserve expectations                            15%
  Treasury yields and real yields                         15%
  DXY market reaction                                     10%
  Labour-market leading indicators                        10%
  Risk sentiment and safe-haven flows                     10%
  **Total**                                          **100%**

These are starting design weights, not validated predictive
coefficients. They must be backtested and adjusted. For an
event-specific analysis, weights should change appropriately. For
example, wage growth should receive more attention during NFP analysis.

The engine must not count correlated indicators as independent
confirmation. ADP, payroll trackers, and other employment measures can
overlap in the information they convey.

### 4.4 Bias logic

A simplified interpretation framework:

**USD bullish** - Employment materially beats consensus. - Wages
accelerate. - Unemployment falls for healthy labour-market reasons. -
Treasury yields rise. - DXY confirms strength.

**USD bearish** - Employment materially misses consensus. - Wages
cool. - Unemployment rises for reasons consistent with labour-market
weakness. - Treasury yields fall. - DXY confirms weakness.

**Mixed** - Payrolls, wages, unemployment, and revisions point in
different directions. - Market reaction does not confirm the headline. -
Data quality or availability is insufficient.

For Gold, the engine should also consider real yields, safe-haven
demand, and market positioning. Gold does not move inversely to DXY in
every market condition.

### 4.5 Example analysis

Example values below are illustrative and must not be treated as actual
historical market data.

**Hypothetical NFP release** - NFP actual: -6K - Forecast: +92K -
Previous: +144K - Average Hourly Earnings MoM: 0.2% - Forecast wages:
0.3% - Unemployment: 4.0% - Forecast unemployment: 4.1%

**Possible AI interpretation** - Payrolls: strongly negative surprise
for USD. - Wages: weaker than expected, reducing wage-inflation
pressure. - Unemployment: positive for USD, contradicting the payroll
result. - Overall: employment and wages lean dovish, while unemployment
provides a counter-signal. - Initial macro bias: USD bearish, Gold
bullish. - Confidence: moderate until DXY and Treasury yields confirm
the reaction.

The platform should explicitly explain why the bias changed from the
pre-release assessment.

------------------------------------------------------------------------

## 5. Technical Chart Analysis

The platform should support chart-based analysis as a separate evidence
layer.

### 5.1 Supported instruments and timeframes

Initial: - XAUUSD - DXY, where chart data is available - EURUSD - USDJPY

Timeframes: - M1 - M5 - M15 - H1 - H4 - Daily

### 5.2 Technical concepts

Analyse and identify:

-   Market structure.
-   Higher highs and higher lows.
-   Lower highs and lower lows.
-   Break of Structure (BOS).
-   Change of Character (CHOCH).
-   Buy-side liquidity.
-   Sell-side liquidity.
-   Equal highs and equal lows.
-   Liquidity sweeps.
-   Displacement.
-   Supply and demand zones.
-   Order blocks.
-   Fair Value Gaps (FVG).
-   Previous day high and low.
-   Previous week high and low.
-   Asian session high and low.
-   London session high and low.
-   New York session behaviour.
-   ATR and volatility.

### 5.3 Liquidity-based XAUUSD framework

The initial Gold framework should support this session model:

1.  Use the Asian session high and low as reference liquidity levels.
2.  Observe London as a potential liquidity-building and distribution
    session.
3.  Assess whether London closes outside the Asian range.
4.  Use the New York session to assess continuation or reversal.
5.  Require price-action confirmation before presenting a potential
    entry.

Example conditional logic: - If London opens and closes below the Asian
low, the New York continuation scenario may favour sells. - If London
opens and closes above the Asian high, the New York continuation
scenario may favour buys. - If London remains inside the Asian range,
treat the market as potentially ranging until a valid break and
confirmation occur.

These are user-configurable trading hypotheses, not universal market
laws.

### 5.4 Technical confirmation requirements

A liquidity sweep alone is not a trade signal.

For a potential BUY: - Price takes sell-side liquidity. - Bullish
displacement appears. - A meaningful bullish BOS or CHOCH is
confirmed. - Price retraces into a valid demand, order-block, or FVG
area. - Risk-to-reward and stop placement are acceptable.

For a potential SELL: - Price takes buy-side liquidity. - Bearish
displacement appears. - A meaningful bearish BOS or CHOCH is
confirmed. - Price retraces into a valid supply, order-block, or FVG
area. - Risk-to-reward and stop placement are acceptable.

The system must distinguish a candle close beyond a level from a
confirmed structural break. Weak breaks and liquidity sweeps should not
automatically be labelled as confirmed BOS.

### 5.5 Chart input methods

Support: - Broker or market-data API integration. - Chart provider
integration where licensing permits. - User-uploaded screenshots. -
User-provided OHLCV CSV files.

For screenshot analysis, state that image-based levels are approximate.
Do not claim exact prices if the chart scale or labels are unreadable.

------------------------------------------------------------------------

## 6. AI Analysis Report Interface

Every generated report should follow a consistent structure.

### Report layout

1.  **Executive bias**
    -   USD direction.
    -   Gold direction.
    -   Confidence.
    -   Timestamp.
2.  **What happened**
    -   Actual versus forecast.
    -   Previous and revisions.
    -   Surprise calculations.
3.  **Why it matters**
    -   Economic interpretation.
    -   Fed implications.
    -   Impact on yields and DXY.
4.  **Evidence for**
    -   Bullish evidence.
    -   Bearish evidence.
5.  **Evidence against**
    -   Contradictory data.
    -   Unconfirmed assumptions.
6.  **Market confirmation**
    -   DXY.
    -   US yields.
    -   Gold reaction.
7.  **Technical outlook**
    -   Structure.
    -   Liquidity.
    -   Key levels.
    -   Confirmation and invalidation.
8.  **Scenarios**
    -   Bullish scenario.
    -   Bearish scenario.
    -   Neutral/no-trade scenario.
9.  **Risk considerations**
    -   Volatility.
    -   Spread widening.
    -   Slippage.
    -   News whipsaws.
    -   Position sizing reminders.
10. **Sources**
    -   Direct source links.
    -   Publication timestamps.
    -   Data provider.
    -   AI-generated interpretation clearly separated from source facts.

### Example dashboard cards

-   Current USD bias.
-   Current Gold bias.
-   Next high-impact event.
-   NFP analysis.
-   DXY trend.
-   Treasury yield direction.
-   Gold market structure.
-   Asian session range.
-   Latest AI report.

------------------------------------------------------------------------

## 7. User Experience and Design

### Design direction

Build a professional financial-analysis dashboard.

Suggested style: - Dark interface as the default. - Clean typography. -
Compact data tables. - Responsive desktop and mobile layouts. - Clear
green, red, and neutral status indicators. - Avoid excessive
animations. - Make the key bias and supporting evidence immediately
visible.

### Main navigation

1.  Dashboard
2.  AI Market Analysis
3.  Economic Calendar
4.  NFP Intelligence
5.  Macro Events
6.  Technical Scanner
7.  Watchlist
8.  Historical Reports
9.  Settings

### Responsive requirements

On mobile: - Bias cards must remain compact. - Tables should be
horizontally scrollable or converted into compact cards. - Chart
controls must not overlap price data. - Reports should use collapsible
sections. - Key direction, confidence, and invalidation should remain
visible.

------------------------------------------------------------------------

## 8. Data Sources and Integrations

Use licensed, reliable sources and document the terms of use.

Potential integrations:

  -----------------------------------------------------------------------
  Data requirement                    Potential source
  ----------------------------------- -----------------------------------
  US economic releases                US Bureau of Labor Statistics

  Jobless claims                      US Department of Labor

  JOLTS                               US Bureau of Labor Statistics

  ADP employment                      ADP Research

  ISM surveys                         Institute for Supply Management

  Challenger layoffs                  Challenger, Gray & Christmas

  Federal Reserve                     Federal Reserve official website

  Fed rate probabilities              CME FedWatch

  Treasury yields                     US Treasury / licensed market-data
                                      provider

  DXY and FX prices                   Licensed market-data provider

  Gold prices                         Broker or licensed market-data
                                      provider

  News and market context             Licensed news API or approved
                                      publisher feeds
  -----------------------------------------------------------------------

### Data-source rules

-   Prefer original government and institutional releases for official
    figures.
-   Store source URLs and publication timestamps.
-   Store retrieval timestamps separately from publication timestamps.
-   Preserve original values and revisions.
-   Do not silently overwrite previous releases.
-   Display missing data as missing, never as zero.
-   Clearly label estimates and unofficial indicators.
-   Respect API rate limits and redistribution licences.
-   Provide a fallback source only when its methodology is understood.

------------------------------------------------------------------------

## 9. AI Architecture

Use a modular architecture so data retrieval, calculations, analysis,
and presentation are independently testable.

### Proposed architecture

``` text
                 WEB FRONTEND
                      |
                 BACKEND API
                      |
             AUTHENTICATION LAYER
                      |
              ANALYSIS ORCHESTRATOR
                      |
        +-------------+-------------+
        |             |             |
   DATA INGESTION  EVENT ENGINE  MARKET ENGINE
        |             |             |
   Economic APIs   NFP/CPI/FOMC   DXY/Gold/Yields
        |             |             |
        +-------------+-------------+
                      |
              NORMALISATION LAYER
                      |
              CALCULATION ENGINE
                      |
                AI ANALYSIS
                      |
             VALIDATION / GUARDRAILS
                      |
               REPORT GENERATOR
                      |
                DATABASE
```

### Suggested technology stack

A practical stack based on the project's Python and AI development
direction:

**Frontend** - Angular - TypeScript - Tailwind CSS -
TradingView chart integration, subject to licensing - Lightweight
Charts, subject to its licence

**Backend** - Python - FastAPI - Pydantic - SQLAlchemy

**AI** - LLM provider abstraction - LangChain or direct model API
calls - Structured JSON outputs - Tool/function calling - Optional RAG
for economic research and historical reports

**Data** - PostgreSQL for users, reports, events, and configuration -
Redis for caching and background-job coordination - Object storage for
chart screenshots and uploaded files

**Background processing** - Celery, Dramatiq, or another task queue -
Scheduled economic-data ingestion - Event-triggered analysis jobs

**Deployment** - Docker - Environment-specific configuration - CI/CD
pipeline - Centralised logging and monitoring

This is a proposed stack, not a mandatory technology choice.

------------------------------------------------------------------------

## 10. Backend Modules and API Design

Suggested service modules:

``` text
app/
├── main.py
├── api/
│   ├── routes/
│   │   ├── dashboard.py
│   │   ├── calendar.py
│   │   ├── nfp.py
│   │   ├── macro.py
│   │   ├── analysis.py
│   │   ├── market.py
│   │   └── reports.py
├── core/
│   ├── config.py
│   ├── security.py
│   └── logging.py
├── integrations/
│   ├── bls.py
│   ├── fred.py
│   ├── ism.py
│   ├── adp.py
│   ├── market_data.py
│   └── news.py
├── services/
│   ├── ingestion_service.py
│   ├── event_service.py
│   ├── nfp_service.py
│   ├── macro_service.py
│   ├── market_service.py
│   ├── bias_engine.py
│   ├── technical_service.py
│   └── report_service.py
├── ai/
│   ├── prompts/
│   ├── schemas/
│   ├── analysis_agent.py
│   └── validation.py
├── models/
├── repositories/
├── workers/
└── tests/
```

### Initial API endpoints

  -------------------------------------------------------------------------------
  Method                  Endpoint                        Purpose
  ----------------------- ------------------------------- -----------------------
  GET                     `/api/dashboard`                Market overview

  GET                     `/api/calendar`                 Economic calendar

  GET                     `/api/events/{event_id}`        Event details

  GET                     `/api/nfp/latest`               Latest NFP inputs and
                                                          release

  POST                    `/api/nfp/analyse`              Generate NFP analysis

  POST                    `/api/analysis/fundamental`     Generate macro analysis

  POST                    `/api/analysis/technical`       Analyse chart or OHLCV
                                                          data

  POST                    `/api/analysis/combined`        Combine fundamental and
                                                          technical evidence

  GET                     `/api/analysis/{analysis_id}`   Retrieve analysis

  GET                     `/api/reports`                  Historical reports

  GET                     `/api/market/quotes`            Latest available market
                                                          quotes
  -------------------------------------------------------------------------------

All endpoints should validate inputs, enforce authentication where
appropriate, and return consistent error structures.

------------------------------------------------------------------------

## 11. Structured AI Output

The AI should return validated JSON rather than unrestricted prose as
its primary internal output.

Example schema:

``` json
{
  "event": "US_NFP",
  "analysis_timestamp": "ISO-8601 timestamp",
  "data_status": "verified",
  "usd_bias": "bearish",
  "xauusd_bias": "bullish",
  "confidence": "moderate",
  "summary": "Payrolls and wage growth missed expectations.",
  "supporting_evidence": [
    "Payrolls missed consensus",
    "Hourly earnings were below forecast"
  ],
  "contradicting_evidence": [
    "Unemployment declined"
  ],
  "market_confirmation": {
    "dxy": "pending",
    "us_two_year_yield": "pending",
    "gold": "pending"
  },
  "bullish_gold_scenario": [],
  "bearish_gold_scenario": [],
  "invalidation_conditions": [],
  "sources": []
}
```

The application should validate the JSON against a schema before
displaying it. The example is illustrative and does not assert that
these are current market conditions.

------------------------------------------------------------------------

## 12. AI Prompt and Reasoning Requirements

The analysis agent must:

1.  Retrieve the latest available data.
2.  Verify release dates and timezones.
3.  Compare actual, forecast, previous, and revised previous values.
4.  Calculate surprises deterministically in code.
5.  Identify missing or stale inputs.
6.  Identify conflicting indicators.
7.  Explain the economic transmission mechanism.
8.  Assess Fed policy implications.
9.  Check DXY and Treasury yield reactions when market data is
    available.
10. Produce conditional USD and XAUUSD biases.
11. Separate facts, interpretations, and assumptions.
12. Cite the source of every material data point.
13. State what would invalidate the bias.
14. Avoid inventing figures, prices, events, or sources.

### Required AI behaviour

-   If actual data is unavailable, say so.
-   If a source is delayed, label it delayed.
-   Never treat forecast as actual.
-   Never treat an unofficial estimate as an official release.
-   Never infer market direction solely from one indicator.
-   Never claim that a trade is guaranteed to win.
-   Never manufacture confidence percentages.
-   Do not recommend an entry without a defined invalidation and risk
    assessment.
-   Do not claim to have checked live prices if no live price feed is
    connected.

------------------------------------------------------------------------

## 13. Historical Analysis and Backtesting

Store every analysis so that predictions can be compared with subsequent
outcomes.

Track: - Initial pre-event bias. - Post-release bias. - Data available
at the time. - Market reaction at 1, 5, 15, 30, and 60 minutes. - DXY
reaction. - Gold reaction. - Treasury yield reaction. - Whether the bias
was correct, incorrect, or inconclusive. - Maximum favourable and
adverse movement where reliable price data is available.

### Performance metrics

-   Directional accuracy.
-   Bullish and bearish accuracy separately.
-   Accuracy by event type.
-   Accuracy by confidence category.
-   False-positive rate.
-   Calibration of confidence.
-   Performance during high-volatility releases.
-   Performance by timeframe.

Do not evaluate the AI only on whether the final daily candle closed in
the predicted direction. Include the timing, volatility, and adverse
movement of the market reaction.

Avoid look-ahead bias: a historical analysis must only use information
available at the original analysis timestamp.

------------------------------------------------------------------------

## 14. Security, Compliance, and Risk Controls

-   Use secure authentication and password hashing.
-   Store API credentials in environment secrets.
-   Never expose private API keys to the frontend.
-   Apply rate limiting.
-   Validate uploaded files.
-   Log data-source failures.
-   Restrict access to user-specific reports.
-   Back up the database.
-   Record AI model and prompt versions.
-   Make data retention configurable.

Display a clear notice that the platform provides educational and
analytical information, not personalised financial advice. The user
remains responsible for trading decisions.

Do not add automated trade execution in the MVP.

------------------------------------------------------------------------

## 15. Development Roadmap

### Phase 1 --- Foundation

-   Project setup.
-   Authentication.
-   Database schema.
-   Dashboard shell.
-   Economic calendar.
-   Data-provider abstraction.
-   Source and timestamp tracking.

**Deliverable:** Working dashboard with verified economic-event data.

### Phase 2 --- NFP Intelligence

-   ADP, claims, JOLTS, Challenger, and ISM data ingestion.
-   NFP release ingestion.
-   Actual-versus-forecast calculations.
-   Revisions.
-   Wage and unemployment analysis.
-   AI NFP report.
-   USD and Gold bias.

**Deliverable:** Complete NFP analysis workflow.

### Phase 3 --- Macro Intelligence

-   CPI and PCE.
-   FOMC decisions and minutes.
-   FedWatch integration.
-   Treasury yield integration.
-   DXY analysis.
-   Macro-event correlation and history.

**Deliverable:** Multi-event fundamental analysis platform.

### Phase 4 --- Technical Intelligence

-   Chart integration.
-   OHLCV ingestion.
-   Market structure.
-   Liquidity levels.
-   BOS and CHOCH.
-   Supply and demand.
-   Session analysis.
-   Screenshot analysis.

**Deliverable:** Technical scanner for Gold and selected FX instruments.

### Phase 5 --- Combined AI Analysis

-   Fundamental and technical evidence fusion.
-   Conditional scenarios.
-   Confirmation and invalidation.
-   Historical report storage.
-   Bias tracking.
-   Backtesting and evaluation.

**Deliverable:** Unified AI market-analysis assistant.

### Phase 6 --- Production Readiness

-   Monitoring.
-   Performance optimisation.
-   User preferences.
-   Mobile experience.
-   Automated data-quality checks.
-   Security review.
-   Deployment and documentation.

**Deliverable:** Production-ready web application.

------------------------------------------------------------------------

## 16. MVP Acceptance Criteria

The first release is complete when:

-   [ ] Users can access a responsive dashboard.
-   [ ] Economic events show actual, forecast, previous, and release
    time.
-   [ ] Missing actual data is not represented as zero.
-   [ ] NFP leading indicators can be viewed together.
-   [ ] The system calculates actual-versus-forecast surprises
    correctly.
-   [ ] Previous-month revisions are preserved.
-   [ ] The AI explains payrolls, wages, unemployment, and revisions
    separately.
-   [ ] The AI identifies conflicting evidence.
-   [ ] The platform produces USD and XAUUSD directional assessments.
-   [ ] Each assessment includes confidence, evidence, and invalidation
    conditions.
-   [ ] Market-data timestamps and sources are visible.
-   [ ] Reports can be saved and retrieved.
-   [ ] The system does not invent unavailable live data.
-   [ ] The application works on desktop and mobile.

------------------------------------------------------------------------

## 17. Important Product Decisions

The following decisions should be confirmed during implementation:

1.  Which market-data provider will supply XAUUSD, DXY, and Treasury
    yields?
2.  Which economic-calendar provider will supply consensus forecasts?
3.  Which LLM provider will power the analysis?
4.  Will users upload charts, connect a chart provider, or both?
5.  Will the first version be private to one user or support multiple
    accounts?
6.  Which deployment environment will host the application?
7.  Which data sources permit storage and redistribution of their data?

Do not begin by integrating every possible provider. Build provider
interfaces and implement one reliable source per data category first.

------------------------------------------------------------------------

## 18. Final Product Objective

The end goal is a unified AI market-analysis website that can explain
**why** the market may move, not merely display a BUY or SELL label.

For every major economic event, the platform should answer:

-   What is the market expecting?
-   What data feeds into the event?
-   What was actually released?
-   Was the result stronger or weaker than expected?
-   What does it mean for inflation and Federal Reserve policy?
-   Is the Dollar strengthening or weakening?
-   How should this affect Gold?
-   Is the actual market reaction confirming the fundamental
    interpretation?
-   What technical conditions would confirm or invalidate a trade
    scenario?

**The platform's central rule: never confuse a fundamental prediction
with a confirmed market move.**

Build the evidence pipeline first, the deterministic calculation engine
second, and the AI interpretation layer third. This makes the analysis
more transparent, testable, and trustworthy.
