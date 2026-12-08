# AI FUNDAMENTALS – SIMPLIFIED MVP IMPLEMENTATION PROMPT

## 1. Project Overview

Build a clean, modern AI-powered fundamental analysis website called **AI Fundamentals**.

The purpose of this platform is to help Forex traders understand economic events, analyse fundamental market conditions and determine how economic developments could influence the US Dollar (USD) and Gold (XAUUSD).

The platform must use AI to interpret economic information and explain potential market direction in simple, understandable language.

This is an analysis and decision-support platform, not an automated trading system.

### Main objective

Help traders answer five questions:

1. What is happening in the economy?
2. Is the economic information bullish or bearish for USD?
3. How could this affect Gold (XAUUSD)?
4. What evidence supports or contradicts the analysis?
5. What should traders watch for next?

Keep the application simple. Avoid unnecessary features, complicated architecture and excessive navigation.

---

## 2. Main Application Sections

Build only FOUR main sections.

### A. Dashboard

Create a compact dashboard displaying:

- Current USD fundamental bias.
- Current XAUUSD fundamental bias.
- Next high-impact economic event.
- Latest economic news.
- Latest AI analysis.
- Important market indicators.

Market indicators should include:
- XAUUSD
- DXY
- US 10-year Treasury yield
- US 2-year Treasury yield

Display the latest available values and timestamps.

Clearly distinguish live, delayed and unavailable data.

### B. Economic Calendar

Create a simple economic calendar showing important economic events.

Initially support:

- Nonfarm Payrolls (NFP).
- Consumer Price Index (CPI).
- Core CPI.
- PCE and Core PCE.
- FOMC interest rate decisions.
- Federal Reserve speeches.
- GDP.
- Retail Sales.
- Initial Jobless Claims.
- JOLTS.

Each event should display:

- Event name.
- Country.
- Date and release time.
- Previous result.
- Forecast.
- Actual result.
- Impact level.

Allow the user to select an event and request AI analysis.

### C. AI Fundamental Analysis

This is the most important part of the application.

Allow users to generate fundamental analysis using the latest available economic information.

The AI must analyse:

**Employment**
- NFP.
- ADP.
- Unemployment rate.
- Average Hourly Earnings.
- Jobless Claims.
- JOLTS.

**Inflation**
- CPI.
- Core CPI.
- PCE.
- Core PCE.
- PPI.

**Federal Reserve**
- Interest rate decisions.
- Fed statements.
- Monetary policy expectations.
- Hawkish and dovish developments.

**Market conditions**
- DXY.
- US Treasury yields.
- Gold price.
- Risk sentiment.

The AI must explain how these factors influence the USD and Gold.

Do not build a separate complicated module for every economic indicator. Keep them together under AI Fundamental Analysis.

### D. Analysis History

Save previously generated AI analyses.

Allow users to:
- View previous reports.
- See the analysis date.
- View the previous USD and Gold bias.
- Open a report to see its full explanation.

---

## 3. AI Analysis Engine

Use the existing Groq API integration.

The AI must retrieve available economic data, interpret it and produce structured analysis.

Every analysis should contain:

1. **USD Direction:** Bullish, Bearish, Neutral or Mixed.
2. **Gold Direction:** Bullish, Bearish, Neutral or Mixed.
3. **Confidence:** Low, Moderate or High.
4. **Economic explanation:** What happened and why it matters.
5. **Supporting evidence:** Factors supporting the direction.
6. **Contradicting evidence:** Factors opposing the direction.
7. **Market confirmation:** Whether DXY, yields and Gold confirm the interpretation.
8. **What to watch next:** Upcoming events or developments.
9. **Invalidation:** What could change the current assessment.

Use simple English. Avoid unnecessarily technical explanations.

### Important AI rules

- Never invent economic figures.
- Never confuse forecasts with actual results.
- Always compare actual results against forecasts.
- Consider previous results and revisions.
- Identify conflicting economic indicators.
- Do not assume every weak employment report is automatically bearish USD.
- Do not assume Gold always moves opposite to DXY.
- Distinguish economic facts from AI interpretation.
- Include timestamps and sources.
- If information is unavailable, clearly say so.
- Never present a prediction as a guaranteed outcome.

---

## 4. NFP Analysis

NFP should receive special attention because it is one of the main economic events traders use to analyse Gold.

When analysing NFP, consider:

- Nonfarm Payrolls.
- Unemployment Rate.
- Average Hourly Earnings.
- Average Weekly Hours.
- Labour Force Participation.
- Previous NFP revisions.

Compare actual results with forecasts and previous readings.

The AI must explain:

- Whether employment is strengthening or weakening.
- Whether wage inflation is increasing or decreasing.
- What this could mean for Federal Reserve policy.
- Whether the results support a hawkish or dovish interpretation.
- Potential USD impact.
- Potential Gold impact.

Identify contradictions between the different NFP components.

---

## 5. AI Output Example

Use the following structure when generating an analysis.

Example values are hypothetical.

### XAUUSD Fundamental Analysis

**Overall bias: BULLISH**

**USD bias: BEARISH**

**Confidence: MODERATE**

**Economic conditions:**
- Inflation is cooling.
- Employment growth is slowing.
- Treasury yields are declining.
- Federal Reserve expectations are becoming more dovish.

**Why this matters:**

Lower inflation and declining Treasury yields could reduce pressure on Gold.

**Supporting evidence:**
- Weaker employment data.
- Lower wage growth.
- Declining Treasury yields.

**Contradicting evidence:**
- Unexpectedly strong consumer spending.
- Potential USD recovery.

**What to watch:**
- Upcoming US inflation data.
- Federal Reserve communication.
- DXY direction.
- Treasury yield movements.

**Invalidation:**

A stronger USD accompanied by rising Treasury yields could weaken the bullish Gold assessment.

---

## 6. Technology Stack

Keep the existing project technology wherever possible.

**Frontend**
- Angular.
- TypeScript.
- Tailwind CSS.

**Backend**
- Python.
- FastAPI.
- Pydantic.

**AI**
- Groq API.
- LangGraph only where it adds clear value.

**Database**
- PostgreSQL.

Do not introduce additional infrastructure unless it is genuinely required.

Do not introduce:
- Multiple AI agents.
- Multiple vector databases.
- Redis.
- Celery.
- Microservices.
- Complicated RAG pipelines.

These are not required for the initial version.

---

## 7. External Integrations

Use a simple provider-based integration structure.

Proposed providers:

- Market data: Twelve Data.
- Economic calendar: Financial Modeling Prep.
- News: Finnhub.
- AI: Existing Groq integration.

Before implementation:

1. Check which integrations already exist.
2. Check existing environment-variable names.
3. Reuse existing working code.
4. Identify missing credentials.
5. Do not overwrite existing configurations.
6. Never expose API keys to the frontend.
7. Never hardcode credentials.

Keep provider integrations replaceable without changing the AI analysis logic.

If an API credential is unavailable, implement the integration structure and clearly indicate that live data is not connected. Do not simulate live data.

---

## 8. Website Design

Create a professional, modern financial dashboard.

Design requirements:

- Dark theme.
- Clean typography.
- Compact dashboard cards.
- Simple navigation.
- Responsive desktop and mobile layouts.
- Green for bullish.
- Red for bearish.
- Neutral colours for mixed conditions.

Avoid excessive animations, unnecessary cards and complicated visualisations.

The user should immediately understand the current fundamental situation without navigating through multiple pages.

---

## 9. Future Enhancements (NOT PART OF MVP)

Do not implement these features now:

- Technical chart scanner.
- Chart screenshot analysis.
- Automatic trading.
- MT4/MT5 integration.
- Telegram notifications.
- Advanced backtesting.
- Complex multi-agent architecture.
- Advanced historical correlation analysis.

Keep the architecture flexible enough to support these features later.

---

## 10. Development Instructions

Before making changes:

1. Inspect the existing frontend and backend.
2. Understand the current folder structure.
3. Identify existing working API endpoints.
4. Check the Groq integration.
5. Review environment configuration.
6. Identify reusable components.

Then implement the simplified MVP incrementally.

Do not unnecessarily rewrite working code.

Ensure:
- Frontend and backend communicate correctly.
- API responses are validated.
- Economic calculations are performed in Python.
- AI receives verified data rather than invented values.
- Analysis reports are saved in PostgreSQL.
- Loading, empty and error states are handled.
- Responsive layouts work properly.

Write basic tests for the economic calculations and AI response validation.

### Final Deliverable

A working AI Fundamentals website with:

1. Dashboard.
2. Economic Calendar.
3. AI Fundamental Analysis.
4. Analysis History.

The application must be able to analyse important US economic events and explain their potential impact on USD and XAUUSD.

**Most important instruction: Keep the application SIMPLE, RELIABLE and USEFUL. Do not overengineer the project. Build the core functionality properly before introducing additional features.**