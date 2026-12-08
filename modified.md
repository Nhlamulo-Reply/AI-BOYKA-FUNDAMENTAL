AI BOYKA FUNDAMENTAL --- Implementation Roadmap
Official data verification, all-event intelligence, geopolitical monitoring and directional bias
Repository: https://github.com/Nhlamulo-Reply/AI-BOYKA-FUNDAMENTAL\
Purpose: Extend the existing application into a reliable AI-powered
fundamental intelligence platform for USD and XAUUSD without making the
project unnecessarily complicated.
1. Objective
Build on the existing FastAPI backend and frontend. The platform must
continuously help the trader understand:
1. What economic, political, geopolitical or market-moving event has
   happened?
2. What is expected to happen, and what actually happened?
3. What information or development is new?
4. What factors could influence the event and its market impact?
5. How could the development affect the USD and Gold (XAUUSD)?
6. Is the directional bias bullish, bearish, neutral or mixed?
7. What evidence supports or contradicts that bias?
8. What would confirm, weaken or invalidate the analysis?
The system must analyse all relevant market-moving events, not only
NFP, CPI or scheduled economic releases. It must also monitor unexpected
developments such as geopolitical escalation, central-bank surprises,
emergency policy announcements, sanctions, military developments, trade
restrictions, energy supply disruptions, banking stress and other
material breaking news.

The platform is an analysis and decision-support tool. It must not
promise outcomes or automatically place trades.
2. Keep the application simple
Retain the existing four main areas:
1. Dashboard --- current market/fundamental overview, latest
   important developments and current USD/Gold directional bias.
2. Economic Calendar --- upcoming and released economic events,
   forecasts, actuals and previous values.
3. AI Fundamental Analysis --- event analysis, geopolitical
   analysis, evidence, market reaction and directional bias.
4. Analysis History --- saved reports, previous bias changes and
   the evidence available at the time.
Do not create a large collection of new navigation modules. Add the
capabilities below inside these existing sections.
3. Repository-first implementation rules
Before changing code:
- Inspect the current repository, architecture, routes, database
  models, frontend components, provider clients, environment variables
  and tests.
- Reuse existing working functionality and naming conventions.
- Do not replace working code simply to introduce a different
  architecture.
- Identify the current implementation for FMP, Finnhub, Twelve Data,
  FRED and Groq.
- Keep existing API contracts compatible where possible. If a contract
  must change, update its frontend caller and tests in the same
  change.
- Do not hardcode API keys, credentials, provider responses or fake
  market data.
- Do not claim a provider is connected or live merely because an
  environment variable says live.
- Do not silently substitute sample/demo data when a live provider
  fails.
- Make changes in small, testable phases. Run relevant tests after
  each phase and report what was actually verified.
4. Data-source strategy
4.1 Primary official sources
Use official sources as the authority for published economic facts. Use
secondary providers for discovery, calendars, consensus estimates and
faster news coverage, not as substitutes for official release
verification.
  Source                                                              Main information to     Role
retrieve                
  US Bureau of Labor Statistics (BLS) --- https://www.bls.gov/ and    Nonfarm payrolls,       Official employment and
https://www.bls.gov/developers/                                     unemployment, wages,    CPI data
CPI, labour-market
tables and revisions    

  Bureau of Economic Analysis (BEA) --- https://www.bea.gov/ and      PCE inflation, GDP,     Official national
https://apps.bea.gov/api/                                           personal income and     accounts and PCE
spending                

  Federal Reserve --- https://www.federalreserve.gov/                 FOMC decisions,         Official
statements, minutes,    monetary-policy
projections, speeches   information
and policy
announcements           

  FRED --- https://fred.stlouisfed.org/ and                           Treasury yields, policy Economic time series
https://fred.stlouisfed.org/docs/api/api_key.html                   rates and historical    and market context
macroeconomic series    

  US Treasury --- https://home.treasury.gov/ and                      Treasury yields, debt,  Treasury and fiscal
https://fiscaldata.treasury.gov/                                    financing announcements information
and official statements 

  CFTC ---                                                            Commitments of Traders, Official futures
https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm   including Gold futures  positioning
positioning             

  US Department of Labor --- https://www.dol.gov/                     Employment-related      Official labour context
announcements and
labour information      

  US Census Bureau --- https://www.census.gov/                        Retail sales, durable   Official economic
goods and trade-related releases
releases                
Institute for Supply Management --- https://www.ismworld.org/       Manufacturing and       Primary publisher for
services PMI releases   ISM survey releases
Use the source's official API or publication page where available.
Respect terms, rate limits, robots/access restrictions and API
conditions. Do not scrape a site if an approved API or feed is
available.
4.2 Secondary sources and discovery
Retain and improve existing providers where useful:
- FMP: calendar and consensus/forecast data, subject to actual
  plan and endpoint availability.
- Finnhub: news discovery and article metadata, subject to actual
  plan and endpoint availability.
- Twelve Data: market prices and OHLC data, subject to actual
  account entitlements.
- CME FedWatch: market-implied Fed rate probabilities; these are
  market expectations, not official Fed forecasts.
- Forex Factory / Investing.com: optional calendar cross-checks.
  Treat them as secondary sources and verify actual results against
  official publishers.
A forecast is not an official fact. Store the forecast provider, value,
retrieval time and any available consensus methodology. If providers
disagree, show the disagreement instead of silently selecting one value.
4.3 Free access and API credentials
Prioritise sources with free official access or free API tiers. Some
services require a free API key, registration or have request limits. Do
not describe a source as unlimited or guaranteed free.

Create or update .env.example with the required variable names and
descriptions. Never commit real keys. Missing credentials must produce a
clear not_configured state, not fabricated data.
5. Universal event intelligence
5.1 Event coverage
The system must support both scheduled and unscheduled events.

Economic and monetary policy - NFP, unemployment, wages,
labour-force participation and revisions. - CPI, core CPI, PCE and core
PCE. - FOMC rate decisions, statements, minutes, press conferences and
projections. - Fed speeches, interviews and changes in policymaker
communication. - GDP, retail sales, PPI, PCE spending, durable goods,
industrial production and business surveys. - Initial and continuing
jobless claims, JOLTS and ADP employment. - Treasury auctions, yield
movements, fiscal announcements and government funding developments. -
Banking, credit, liquidity and financial-stability developments.

Geopolitical and political developments - Wars, military actions,
escalation, ceasefire negotiations and peace agreements. - Sanctions,
tariff announcements, trade restrictions and trade negotiations. -
US-China relations and other major-power tensions. - Elections,
government changes, political instability and policy uncertainty. -
Diplomatic negotiations, treaties and international disputes. -
Shipping-lane disruption, strategic chokepoints and supply-chain
disruption. - Energy supply disruptions, oil and gas infrastructure
incidents and OPEC-related developments. - Sovereign debt stress,
defaults, capital controls and emergency financial measures. -
Unexpected government, central-bank or international-organisation
announcements.

Other market-moving developments - Major central-bank actions
outside the US where they materially affect USD or Gold. - Significant
banking failures, market liquidity events and systemic risk. - Major
commodity supply shocks. - Material changes in global risk sentiment. -
Unexpected events that affect inflation expectations, interest-rate
expectations, the USD, real yields or safe-haven demand.

This is a relevance-based monitoring system, not a requirement to ingest
every news article on the internet. Filter for developments with a
plausible transmission path to USD, Gold or the macroeconomic outlook.
5.2 Event classification
Every detected item should be classified with:
- Event category and subcategory.
- Scheduled or unscheduled.
- Country/region and relevant institutions/actors.
- Event status: rumour/unconfirmed, developing, confirmed, resolved or
  corrected.
- First reported time and latest update time.
- Expected or actual event time, where known.
- Affected markets: USD, XAUUSD, yields, DXY, oil, equities or other
  relevant markets.
- Importance: low, medium, high or critical.
- Confidence in the underlying information.
- Whether it is new information or an update to an existing event.
Do not treat a rumour, social-media post or single unverified report as
confirmed fact.
5.3 Event grouping and updates
Avoid creating a separate event for every article about the same
incident.
- Group related articles and official statements under one event/case.
- Maintain a chronological event timeline.
- Detect material changes: escalation, de-escalation, official
  confirmation, denial, new sanctions, revised policy, ceasefire,
  disruption or resolution.
- Compare each new report with the latest known event state.
- Update the existing event when it is genuinely the same developing
  story.
- Create a new event when it is materially distinct.
- Preserve previous analysis versions so users can see how the bias
  changed and why.
- Show a visible NEW UPDATE indicator and the time of the update.
- Re-run the analysis when material new evidence arrives, not for
  every duplicate article.
- Do not change the bias just because a new article exists; explain
  what new evidence changed the assessment.
The dashboard should show the latest important developments and the last
successful news refresh time.
6. Directional-bias engine
Directional bias is a core feature. It must be produced for every
relevant event and for the overall current market outlook.
6.1 Required bias outputs
For every analysis, return:
- USD bias: Bullish, Bearish, Neutral or Mixed.
- Gold (XAUUSD) bias: Bullish, Bearish, Neutral or Mixed.
- Time horizon: Immediate reaction, intraday, short-term (1--5
  sessions) or medium-term (weeks).
- Confidence: Low, Moderate or High.
- Event importance: Low, Medium, High or Critical.
- Evidence supporting the bias.
- Evidence contradicting the bias.
- What the market has already priced in.
- What would confirm the view.
- What would weaken or invalidate the view.
- Next event or development to monitor.
- Last updated timestamp.
Never force a bullish or bearish answer when the evidence is mixed or
insufficient. Neutral and Mixed are valid outcomes.
6.2 Explain the transmission path
The AI must explain how the event could affect the market, not merely
label the headline.

For USD, consider: - Expected Federal Reserve policy and interest-rate
path. - US growth, inflation and labour-market outlook. - Relative
policy expectations versus other major central banks, where relevant. -
Treasury yields and real yields. - Risk sentiment and demand for USD
liquidity. - Fiscal and sovereign-risk implications.

For Gold, consider: - US real yields and nominal Treasury yields. -
USD/DXY direction. - Inflation expectations and Fed policy
expectations. - Safe-haven demand and geopolitical risk. - Central-bank
demand and official-sector activity when reliable information is
available. - Futures positioning and COT data, including its reporting
delay. - Liquidity, volatility and whether the event is already priced
in.

Do not assume Gold always moves opposite to the USD. In a severe risk
event, both USD and Gold may strengthen. In other conditions, the USD
can strengthen while Gold falls due to rising real yields. Explain the
actual transmission path and conflicting forces.
6.3 Event-specific interpretation
Do not use one generic rule for every event.

Examples: - NFP: assess payrolls, unemployment, wages, hours,
participation, sector mix and revisions together. - CPI/PCE: assess
headline and core measures, monthly and annual rates, components, base
effects and implications for Fed policy. - FOMC: compare the
decision with expectations, then analyse statement wording, projections,
press conference and changes in policy guidance. - Geopolitical
escalation: assess confirmation, severity, duration, geographic and
economic exposure, energy/shipping impact, sanctions, diplomatic
responses and safe-haven demand. - Ceasefire or de-escalation:
assess whether it is confirmed, durable and implemented; do not
automatically assume safe-haven demand disappears. -
Tariffs/sanctions: assess who imposed them, who is affected,
implementation dates, exemptions, retaliation risk, inflation and growth
channels. - Treasury/yield shock: identify whether the move is
driven by inflation expectations, real yields, term premium, supply or
policy expectations where data permits.
7. News and geopolitical analysis requirements
For every important news item or developing geopolitical event, the AI
should answer:
1. What happened? State confirmed facts separately from claims or
   reports.
2. What is new compared with the previous update?
3. Who is involved and what are their stated positions?
4. What caused or contributed to the event, based on available
   evidence?
5. What could happen next? Present scenarios, not predictions stated as
   facts.
6. What is the direct economic impact?
7. What are the indirect effects on inflation, growth, trade, energy,
   supply chains and monetary policy?
8. What is the likely impact on USD?
9. What is the likely impact on Gold?
10. What other assets or indicators could confirm the reaction?
11. What evidence contradicts the initial interpretation?
12. What developments would change the directional bias?
For geopolitical events, assess: - Confirmed facts versus allegations,
speculation and propaganda. - Statements from relevant governments and
recognised institutions. - Independent corroboration from reputable news
organisations. - Escalation and de-escalation signals. - Sanctions,
tariffs, military and diplomatic developments. - Energy, shipping, trade
and supply-chain exposure. - Potential inflationary and growth
consequences. - Safe-haven demand and possible changes in market
liquidity.

Use neutral, careful language. Do not make unsupported claims about
responsibility, intent, casualties or military outcomes. If reports
conflict, show the disagreement and lower confidence.
8. Source verification, provenance and data quality
Every economic observation and important news claim must carry
provenance.

Store, where applicable: - Source name and source type: official,
secondary, market-derived or unverified. - Source URL. - Provider's
original identifier. - Publication timestamp in UTC. - Event/reference
period. - Retrieval timestamp in UTC. - Actual, forecast, previous and
revised values as separate fields. - Unit, currency, frequency and
seasonal-adjustment basis where applicable. - Data status: verified,
pending verification, conflicting, stale, unavailable or corrected. -
Raw source payload or a safe, auditable reference to it. - Normalised
value used by the analysis.

Rules: - Official actuals must be checked against the original
publisher. - Forecasts must retain the identity of the forecast
provider. - Never compare values with different units, periods or
adjustment bases without explaining the difference. - Preserve revisions
and corrections rather than overwriting historical values. - If sources
disagree, display both values and explain the discrepancy. - If data is
stale or unavailable, clearly disclose it. - AI-generated summaries are
interpretations, not source evidence. - Provide clickable citations
beside the claims they support. - Do not cite an article that does not
support the associated claim.
Freshness rules
Define configurable freshness thresholds by data type. For example, a
live quote, an economic release, a weekly COT report and an FOMC
statement must not use the same stale-data rule.

Show: - Published: when the source published the information. -
Retrieved: when the application fetched it. - Last checked: when the
provider was last checked successfully. - Status: current, delayed,
stale, unavailable or unverified.

Do not describe delayed or historical data as live.
9. Market confirmation
Use available, entitled market feeds to compare the fundamental thesis
with market behaviour.

Minimum useful confirmation: - XAUUSD price and OHLC. - DXY or a clearly
labelled USD proxy. - US 2-year Treasury yield. - US 10-year Treasury
yield. - Real yields where a reliable series is available. - Optional
oil prices for energy/geopolitical shocks.

For event-driven analysis: - Record the event timestamp. - Compare price
behaviour before and after the event over defined windows. - Distinguish
initial spike, retracement and sustained reaction. - Show the direction
and percentage/point change where valid. - Identify missing feeds rather
than guessing. - Do not claim causation from price correlation alone.

Market-feed status must be verified from actual provider responses and
account entitlements. An environment setting alone must never prove that
a feed is live.
10. AI architecture and analysis controls
Keep the current architecture unless inspection proves a change is
necessary:
- Existing frontend.
- Existing FastAPI backend.
- Existing database and report persistence.
- Existing Groq integration.
Use deterministic Python code for: - Data validation and
normalisation. - Surprise calculations. - Percentage and yield
changes. - Timestamp handling. - Freshness checks. - Source verification
status. - Event deduplication and update detection. - Bias input scoring
where rules are explicitly defined.

Use Groq for: - Summarising verified information. - Explaining economic
and geopolitical transmission paths. - Comparing supporting and
contradicting evidence. - Producing structured scenario analysis and
directional-bias explanations.

Do not let the language model invent missing figures, source links,
timestamps, quotes or market prices. Pass it structured, source-backed
inputs. Require structured output validation. If required inputs are
missing, return a qualified analysis or insufficient_data.

Do not introduce multiple agents, vector databases, complex RAG or
microservices for this scope. A simple event pipeline and a single
well-structured analysis service are sufficient.
11. Suggested structured analysis response
Keep a consistent response schema, adapting existing models rather than
duplicating them.
{
  "event_id": "stable-event-id",
  "event_title": "US CPI release",
  "event_category": "inflation",
  "event_status": "confirmed",
  "is_new_update": false,
  "last_updated": "ISO-8601 UTC timestamp",
  "summary": "Short factual summary",
  "confirmed_facts": [],
  "unconfirmed_claims": [],
  "what_changed": [],
  "economic_implications": [],
  "usd_bias": {
    "direction": "bullish|bearish|neutral|mixed",
    "confidence": "low|moderate|high",
    "time_horizon": "immediate|intraday|short_term|medium_term",
    "supporting_evidence": [],
    "contradicting_evidence": [],
    "confirmation_conditions": [],
    "invalidation_conditions": []
  },
  "gold_bias": {
    "direction": "bullish|bearish|neutral|mixed",
    "confidence": "low|moderate|high",
    "time_horizon": "immediate|intraday|short_term|medium_term",
    "supporting_evidence": [],
    "contradicting_evidence": [],
    "confirmation_conditions": [],
    "invalidation_conditions": []
  },
  "market_confirmation": {
    "dxy": "confirmed|not_confirmed|unavailable",
    "us_2y_yield": "confirmed|not_confirmed|unavailable",
    "us_10y_yield": "confirmed|not_confirmed|unavailable",
    "gold_price": "confirmed|not_confirmed|unavailable"
  },
  "scenarios": [],
  "next_things_to_watch": [],
  "sources": [],
  "data_quality": {
    "status": "verified|partial|conflicting|stale|unavailable",
    "missing_data": [],
    "warnings": []
  }
}
This is a target contract, not an instruction to break existing API
clients. Reconcile it with the existing Pydantic schemas and migrate
incrementally.
12. Frontend requirements
Keep the UI compact, responsive and easy to understand, including on a
phone.
Dashboard
- Current USD bias and Gold bias.
- Confidence and time horizon.
- Last updated time.
- Most important scheduled events.
- Latest material news/geopolitical developments.
- Alerts when a material update changes the bias.
- Visible source/data freshness status.
Economic Calendar
- Upcoming and released events.
- Importance, country, event time and status.
- Forecast, actual, previous and revised values where available.
- Surprise relative to forecast.
- Link to official release and forecast provider.
- Open the event's full AI analysis.
AI Fundamental Analysis
- Event summary and what changed.
- USD and Gold directional bias.
- Confidence and time horizon.
- Supporting and contradicting evidence.
- Economic/geopolitical transmission path.
- Market confirmation.
- Scenarios, invalidation and next things to watch.
- Source links and publication/retrieval timestamps.
Analysis History
- Save each analysis version.
- Show bias changes over time.
- Explain which new evidence caused a change.
- Preserve the original source snapshot/reference used for each
  report.
Do not use colour as the only indication of direction. Always display
the words Bullish, Bearish, Neutral or Mixed.
13. Backend implementation areas
Inspect and extend the existing services. Names below are suggested
responsibilities; reuse current modules if equivalent functionality
already exists.
- Official data adapters: BLS, BEA, Federal Reserve, FRED,
  Treasury, CFTC, Census and other relevant release publishers.
- Calendar adapter: existing FMP integration for schedules and
  consensus, with clear provider attribution.
- News discovery adapter: existing Finnhub integration and
  additional reputable/official sources where needed.
- Event normaliser: convert different provider formats into a
  common event structure.
- Event deduplicator/updater: group related coverage and identify
  material changes.
- Verification service: compare secondary data with official
  publishers and record provenance.
- Market data service: existing Twelve Data integration, with
  actual entitlement/status checks.
- Bias engine: deterministic inputs and transparent evidence; AI
  explains the result.
- Analysis service: structured Groq requests with strict schema
  validation.
- History service: save report versions and event timelines.
Do not create a service just to match this list if the current code
already performs the same responsibility.
14. Database requirements
Reuse the existing persistence layer and migrations approach. Add or
extend models only where required.

The application should be able to retain: - Normalised events. - Event
source records and article references. - Event updates and timeline
entries. - Economic observations and revisions. - Forecast records with
provider attribution. - Market observations and timestamps. - Analysis
reports and versions. - Bias history and reasons for changes.

Use stable event identifiers and source identifiers to prevent
duplicates. Store timestamps in UTC. Keep enough provenance to reproduce
why an earlier report reached its conclusion.

Avoid storing unnecessary full copyrighted news articles. Store source
metadata, URLs, permitted excerpts and concise summaries in accordance
with provider terms.
15. Reliability, security and operations
- Store secrets only in environment variables or a suitable secret
  manager.
- Keep .env out of version control.
- Validate all external responses before using them.
- Add request timeouts, bounded retries and provider-specific
  rate-limit handling.
- Avoid retry loops that can exhaust free API quotas.
- Cache appropriate official releases and historical series.
- Log provider failures without logging API keys or sensitive data.
- Expose provider health and last-successful-fetch timestamps.
- Make ingestion idempotent so repeated polling does not duplicate
  events.
- Use UTC internally and display event times in the user's configured
  timezone.
- Add authentication and authorisation before public multi-user
  deployment.
- Configure production database migrations and backups.
- Do not execute trades or expose broker credentials as part of this
  project phase.
16. Testing and acceptance criteria
Official data
- BLS NFP/CPI responses are parsed and mapped correctly.
- BEA PCE/GDP responses are parsed and mapped correctly.
- FOMC statements and meeting information are attributed to the
  Federal Reserve.
- FRED series include units, observation dates and retrieval
  timestamps.
- CFTC positioning includes its reporting period and publication date.
- Missing credentials and provider outages produce explicit
  unavailable states.
- Revisions do not overwrite original historical values.
News and geopolitics
- Duplicate reports about one event are grouped.
- A material new development updates the existing event timeline.
- Unverified claims remain labelled unverified.
- Conflicting reports lower confidence and are shown transparently.
- The system does not change bias without explaining the new evidence.
- Old events are not presented as breaking news.
- Important official statements can be added even when they are not on
  the economic calendar.
Directional bias
- Every completed event analysis returns both USD and Gold bias.
- Bias supports Bullish, Bearish, Neutral and Mixed.
- Every bias includes a time horizon and confidence.
- Supporting and contradicting evidence are both considered.
- Missing market data is labelled unavailable.
- A strong USD does not automatically force a bearish Gold bias, and
  vice versa.
- No analysis claims certainty or guaranteed price direction.
Frontend and history
- Source links and timestamps are visible.
- Users can distinguish actual, forecast, previous and revised
  figures.
- Users can identify new event updates.
- Previous report versions and bias changes remain accessible.
- Dashboard and analysis remain usable on mobile.
- Loading, empty, stale, error and partial-data states are handled.
Test execution
- Add unit tests for each new adapter using saved, sanitised fixtures.
- Add tests for event grouping, material update detection and source
  conflicts.
- Add tests for bias output validation and missing evidence.
- Add integration tests against real provider endpoints only when
  credentials are configured.
- Clearly separate mocked tests from live-provider verification.
- Run the full existing test suite and frontend checks before
  declaring a phase complete.
17. Phased delivery plan
Phase 1 --- Official economic verification
1. Inspect existing feed and analysis implementations.
2. Add BLS integration.
3. Add BEA integration.
4. Improve Federal Reserve official release retrieval.
5. Improve FRED series metadata and freshness.
6. Add CFTC COT retrieval.
7. Verify actuals, forecasts, previous values and revisions separately.
8. Add tests and show official source links in the UI.
Completion condition: Key US economic data used by the analysis can
be traced to its official publisher, with forecast data clearly
attributed to its provider.
Phase 2 --- All-event news and geopolitical intelligence
1. Improve news discovery and source metadata.
2. Add official government, central-bank and recognised institutional
   announcements.
3. Classify relevant scheduled and unscheduled events.
4. Group duplicate coverage into event records.
5. Detect material new updates and maintain event timelines.
6. Analyse economic, geopolitical, energy, trade and financial
   transmission channels.
7. Re-run analysis when material evidence changes.
8. Show new updates and the reason for any bias change.
Completion condition: The application can analyse both scheduled
economic releases and relevant breaking developments, not only calendar
events.
Phase 3 --- Directional bias and market confirmation
1. Standardise USD and Gold bias output.
2. Add time horizon, confidence and supporting/contradicting evidence.
3. Improve event-specific reasoning.
4. Add DXY, Treasury-yield and Gold reaction confirmation where feeds
   permit.
5. Record pre-event and post-event market behaviour.
6. Add confirmation and invalidation conditions.
Completion condition: Each relevant event produces an explainable
USD and XAUUSD bias with evidence and clear data-quality warnings.
Phase 4 --- UI, history and reliability
1. Complete compact dashboard summaries.
2. Add event update timeline and source citations.
3. Preserve analysis versions and bias changes.
4. Improve mobile layout and error/empty/stale states.
5. Add provider health checks, rate-limit handling and caching.
6. Complete deployment configuration, migrations, secrets handling and
   authentication as needed.
Completion condition: The user can follow an event from first report
through updates and understand why the directional bias changed.
18. Explicitly out of scope for this implementation
Do not add these features in this work unless separately requested:
- Automatic trade execution.
- MT4/MT5 expert advisor integration.
- Advanced chart pattern or liquidity scanner.
- Screenshot-based chart analysis.
- Telegram alerts.
- Backtesting and strategy optimisation.
- Multiple autonomous AI agents.
- Vector databases or complex RAG.
- Microservice decomposition.
Keep the architecture extensible, but finish reliable fundamental
intelligence first.
19. Final instructions to the coding assistant
Work directly in the existing repository and implement the phases
incrementally.

Before each phase: 1. State which existing files and functions will be
reused or changed. 2. Identify any assumptions and provider/API
limitations. 3. Do not claim an integration is complete until it has
tests and its data path is verified.

After each phase: 1. Summarise files changed. 2. List endpoints and UI
behaviour added or changed. 3. Report tests run and their actual
results. 4. Identify any credentials or manual setup still required. 5.
List incomplete work honestly.

Highest priority: trustworthy official data, broad event and
geopolitical coverage, material-update detection, and transparent
USD/XAUUSD directional bias. The AI must explain the evidence; it must
never manufacture it.