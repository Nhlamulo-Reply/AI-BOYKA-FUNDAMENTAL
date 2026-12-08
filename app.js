const $ = (selector, root = document) => root.querySelector(selector);
const content = $('#content');
const API_BASE = 'http://127.0.0.1:8000';
const navItems = [...document.querySelectorAll('.nav-item[data-view]')];
const viewTitles = {
  dashboard: ['Dashboard', 'Live market, macro and economic-event data'],
  calendar: ['Economic Calendar', 'US economic releases from the configured calendar provider'],
  analysis: ['AI Fundamental Analysis', 'Groq analysis based only on available provider data'],
  history: ['Analysis History', 'Previously generated and saved analyses']
};
let selectedEvent = null;
let latestAnalysis = null;

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers }
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(body.error?.message || `API request failed (${response.status}).`);
  }
  return body;
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[character]);
}

function safeExternalUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : '#';
  } catch {
    return '#';
  }
}

function formatNumber(value, digits = 3) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return 'Unavailable';
  return Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
}

function formatTime(value) {
  if (!value) return 'Timestamp unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? escapeHtml(value) : date.toLocaleString();
}

function stateLabel(status) {
  if (status === 'live') return 'Live';
  if (status === 'delayed') return 'Delayed';
  if (status === 'stale') return 'Stale';
  return 'Unavailable';
}

function statusBadge(status) {
  const stateClass = status === 'live' ? 'is-live' : status === 'delayed' ? 'is-delayed' : status === 'stale' ? 'is-stale' : '';
  return `<span class="data-status ${stateClass}">${stateLabel(status)}</span>`;
}

function pageHead(title, subtitle, actions = '') {
  return `<div class="page-head">
    <div><h1>${escapeHtml(title)}</h1><p>${escapeHtml(subtitle)}</p></div>
    ${actions ? `<div class="head-actions">${actions}</div>` : ''}
  </div>`;
}

function setMarketStatus(text, online) {
  const status = $('#marketStatus');
  const dot = $('.live-dot');
  status.textContent = text;
  dot.classList.toggle('degraded', online);
  dot.classList.toggle('offline', !online);
}

async function updateProviderStatus() {
  try {
    const result = await apiRequest('/api/provider-status');
    const connected = Object.values(result.providers).some(provider => provider.configured);
    setMarketStatus(connected ? 'Data providers configured' : 'Live feeds not configured', connected);
  } catch {
    setMarketStatus('API offline', false);
  }
}

function quoteCard(quote) {
  return `<article class="card feed-card">
    <div class="feed-card-head"><strong>${escapeHtml(quote.symbol)}</strong>${statusBadge(quote.status)}</div>
    <div class="feed-value">${formatNumber(quote.value, quote.symbol === 'EURUSD' ? 5 : 3)}</div>
    <div class="feed-meta">${quote.change_percent == null ? 'Change unavailable' : `${formatNumber(quote.change_percent, 2)}%`}</div>
    <div class="feed-meta">${escapeHtml(quote.provider || 'Twelve Data')} · ${formatTime(quote.timestamp)}</div>
    ${quote.message ? `<p class="feed-error">${escapeHtml(quote.message)}</p>` : ''}
  </article>`;
}

function indicatorCard(indicator) {
  return `<article class="card feed-card">
    <div class="feed-card-head"><strong>${escapeHtml(indicator.series)}</strong>${statusBadge(indicator.status)}</div>
    <div class="feed-value">${indicator.value == null ? 'Unavailable' : `${formatNumber(indicator.value, 3)}%`}</div>
    <div class="feed-meta">${escapeHtml(indicator.provider || 'FRED')} · ${formatTime(indicator.timestamp)}</div>
    ${indicator.message ? `<p class="feed-error">${escapeHtml(indicator.message)}</p>` : ''}
  </article>`;
}

function dashboardView() {
  content.innerHTML = `${pageHead(viewTitles.dashboard[0], viewTitles.dashboard[1], '<button class="btn" type="button" id="refreshDashboard">Refresh</button><button class="btn primary" type="button" id="startAnalysis">Generate analysis</button>')}
    <section class="bias-grid" id="currentBias">
      <article class="card bias-card"><div class="card-label">USD fundamental bias</div><div class="bias-value"><span class="bias-name neutral">Unavailable</span></div></article>
      <article class="card bias-card"><div class="card-label">Gold fundamental bias</div><div class="bias-value"><span class="bias-name neutral">Unavailable</span></div></article>
      <article class="card bias-card"><div class="card-label">Latest AI confidence</div><div class="bias-value"><span class="bias-name neutral">Unavailable</span></div></article>
    </section>
    <section class="section-block">
      <h2 class="section-title">Market indicators</h2>
      <div class="feed-grid" id="marketIndicators"><div class="empty-state">Loading provider data…</div></div>
    </section>
    <section class="section-block">
      <h2 class="section-title">Official US economic data</h2>
      <div class="feed-grid" id="officialIndicators"><div class="empty-state">Loading BLS and BEA data…</div></div>
    </section>
    <section class="section-block">
      <h2 class="section-title">Breaking developments</h2>
      <div class="feed-grid" id="latestDevelopments"><div class="empty-state">Loading sourced updates…</div></div>
    </section>
    <section class="dashboard-grid">
      <article class="card feed-panel">
        <div class="panel-head"><div class="panel-title">Next high-impact event</div></div>
        <div id="nextEvent" class="empty-state">Loading economic calendar…</div>
      </article>
      <article class="card feed-panel">
        <div class="panel-head"><div class="panel-title">Latest market news</div></div>
        <div id="latestNews" class="empty-state">Loading news…</div>
      </article>
    </section>
    <section class="section-block">
      <h2 class="section-title">Latest AI analysis</h2>
      <div id="latestAnalysis" class="empty-state">Loading analysis history…</div>
    </section>
    <section class="section-block">
      <h2 class="section-title">Provider status</h2>
      <div id="providerSummary" class="provider-summary">Loading provider status…</div>
    </section>`;

  $('#startAnalysis').addEventListener('click', () => setView('analysis'));
  $('#refreshDashboard').addEventListener('click', loadDashboard);
  loadDashboard();
}

async function loadDashboard() {
  const indicators = $('#marketIndicators');
  if (!indicators) return;
  indicators.innerHTML = '<div class="empty-state">Loading provider data…</div>';
  try {
    const [dashboard, providerResult] = await Promise.all([
      apiRequest('/api/dashboard'),
      apiRequest('/api/provider-status')
    ]);
    const quotes = dashboard.market?.quotes || [];
    const yields = dashboard.market?.yields || [];
    indicators.innerHTML = [...quotes.map(quoteCard), ...yields.map(indicatorCard)].join('') ||
      '<div class="empty-state">No provider data returned.</div>';
    renderOfficialIndicators(dashboard.official_economic_data);
    renderDevelopments(dashboard.latest_developments || [], dashboard.providers || {});
    renderNextEvent(dashboard.next_high_impact_event, dashboard.providers?.calendar);
    renderNews(dashboard.latest_news || [], dashboard.providers?.news, dashboard.news_retrieved_at);
    renderCurrentBias(dashboard.latest_analysis);
    renderLatestAnalysis(dashboard.latest_analysis);
    renderProviderSummary(dashboard.providers, providerResult.storage);
  } catch (error) {
    indicators.innerHTML = `<div class="empty-state">Could not load live data: ${escapeHtml(error.message)}</div>`;
    $('#nextEvent').textContent = 'Economic event data unavailable.';
    $('#latestNews').textContent = 'News data unavailable.';
    $('#latestAnalysis').textContent = 'Analysis history unavailable.';
    $('#providerSummary').textContent = error.message;
  }
}

function renderCurrentBias(report) {
  const analysis = report?.analysis;
  const target = $('#currentBias');
  if (!target || !analysis) return;
  const usd = analysis.usd_bias || { direction: analysis.usd_direction, confidence: analysis.confidence };
  const gold = analysis.gold_bias || { direction: analysis.gold_direction, confidence: analysis.confidence };
  target.innerHTML = [
    ['USD fundamental bias', usd.direction, usd.time_horizon, usd.confidence],
    ['Gold fundamental bias', gold.direction, gold.time_horizon, gold.confidence],
    ['Latest AI confidence', analysis.confidence, null, null]
  ].map(([label, value, horizon, confidence]) => `<article class="card bias-card">
    <div class="card-label">${escapeHtml(label)}</div>
    <div class="bias-value"><span class="bias-name ${biasClass(value)}">${escapeHtml(value || 'Unavailable')}</span></div>
    ${horizon || confidence ? `<div class="feed-meta">${escapeHtml(horizon || '')}${horizon && confidence ? ' · ' : ''}${escapeHtml(confidence || '')}</div>` : ''}
    <div class="feed-meta">${statusLabel(analysis.data_status)} · ${formatTime(report.created_at)}</div>
  </article>`).join('');
}

function statusLabel(status) {
  return status === 'live' ? 'Live data' : status === 'delayed' ? 'Delayed data' : status === 'stale' ? 'Stale historical data' : 'Unavailable data';
}

function renderNextEvent(event, providerState) {
  const target = $('#nextEvent');
  if (!event) {
    target.innerHTML = `<p>No upcoming high-impact event is available from the calendar feed.</p>${statusBadge(providerState)}`
      + (providerState === 'unavailable' ? '<p class="feed-meta">Configure FMP_API_KEY in backend/.env.</p>' : '');
    return;
  }
  target.innerHTML = `<div class="event-name">${escapeHtml(event.event)}</div>
    <p>${escapeHtml(event.country)} · ${formatTime(event.date)} · ${statusBadge('live')}</p>
    <div class="insight-row"><span>Actual</span><strong>${escapeHtml(event.actual ?? 'Not released')}</strong></div>
    <div class="insight-row"><span>Forecast</span><strong>${escapeHtml(event.forecast ?? 'Unavailable')}</strong></div>
    <div class="insight-row"><span>Previous</span><strong>${escapeHtml(event.previous ?? 'Unavailable')}</strong></div>
    <button class="btn primary" type="button" id="analyzeNextEvent">Analyze event</button>`;
  $('#analyzeNextEvent').addEventListener('click', () => {
    selectedEvent = event.event;
    setView('analysis');
  });
}

function renderNews(articles, providerState, retrievedAt) {
  const target = $('#latestNews');
  if (!articles.length) {
    target.innerHTML = `<p>No news articles are available.</p>${statusBadge(providerState)}`
      + `<p class="feed-meta">Last news feed check: ${formatTime(retrievedAt)}</p>`
      + (providerState === 'unavailable' ? '<p class="feed-meta">Configure FINNHUB_API_KEY in backend/.env.</p>' : '');
    return;
  }
  target.innerHTML = articles.slice(0, 5).map(article => `<article class="news-item">
    <a href="${escapeHtml(safeExternalUrl(article.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(article.headline)}</a>
    <p>${escapeHtml(article.source || 'Finnhub')} · secondary discovery / unverified · ${formatTime(article.published_at)}</p>
  </article>`).join('') + `<div class="feed-meta">${providerState === 'live' ? 'Last successful news refresh' : 'Last news feed check'}: ${formatTime(retrievedAt)} · ${stateLabel(providerState)}</div>`;
}

function renderProviderSummary(providers = {}, storage = 'Unknown') {
  const labels = {
    market: 'Twelve Data · prices/candles',
    calendar: 'Financial Modeling Prep · calendar',
    news: 'Finnhub · market news',
    yields: 'FRED · Treasury yields',
    bls: 'BLS · CPI and employment',
    bea: 'BEA · PCE and GDP',
    federal_reserve: 'Federal Reserve · statements and FOMC schedule',
    cftc: 'CFTC · gold futures positioning'
  };
  $('#providerSummary').innerHTML = Object.entries(labels).map(([key, label]) => `
    <div class="provider-row"><span>${label}</span>${statusBadge(providers[key])}</div>
  `).join('') + `<div class="provider-row"><span>Analysis history storage</span><strong>${escapeHtml(storage)}</strong></div>`;
}

function renderOfficialIndicators(data = {}) {
  const target = $('#officialIndicators');
  if (!target) return;
  const indicators = data.indicators || [];
  const cards = indicators.map(officialIndicatorCard);
  const positioning = data.cftc?.positioning;
  if (positioning) cards.push(cftcPositionCard(positioning, data.cftc.status));
  const nextMeeting = (data.fomc?.events || [])
    .filter(meeting => meeting.status === 'scheduled' && meeting.date >= new Date().toISOString().slice(0, 10))
    .sort((left, right) => left.date.localeCompare(right.date))[0];
  if (nextMeeting) cards.push(fomcMeetingCard(nextMeeting));
  target.innerHTML = cards.length
    ? cards.join('')
    : '<div class="empty-state">No official economic observations are available.</div>';
}

function cftcPositionCard(positioning, status) {
  const sourceUrl = safeExternalUrl(positioning.reference_url || positioning.source_url);
  const net = positioning.managed_money_net;
  return `<article class="card feed-card">
    <div class="feed-card-head"><strong>Gold managed-money positioning</strong>${statusBadge(status)}</div>
    <div class="feed-value">${formatNumber(net, 0)}</div>
    <div class="feed-meta">Net futures positions · report ${escapeHtml(positioning.report_date || 'unavailable')}</div>
    <div class="feed-meta">Long ${formatNumber(positioning.managed_money_long, 0)} · Short ${formatNumber(positioning.managed_money_short, 0)}</div>
    <div class="feed-meta">Change in net: ${formatNumber(positioning.change_in_managed_money_net, 0)} · ${formatNumber(positioning.open_interest, 0)} open interest</div>
    <div class="feed-meta">CFTC weekly report · retrieved ${formatTime(positioning.retrieved_at)}</div>
    ${sourceUrl !== '#' ? `<a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">View CFTC source</a>` : ''}
  </article>`;
}

function fomcMeetingCard(meeting) {
  const sourceUrl = safeExternalUrl(meeting.statement_url || meeting.source_url);
  return `<article class="card feed-card">
    <div class="feed-card-head"><strong>Next FOMC decision</strong><span class="data-status">${escapeHtml(meeting.status)}</span></div>
    <div class="feed-value">${escapeHtml(meeting.date)}</div>
    <div class="feed-meta">Meeting dates: ${escapeHtml(meeting.meeting_start)} to ${escapeHtml(meeting.meeting_end)} · date only</div>
    <div class="feed-meta">Official Federal Reserve schedule · no release time supplied · retrieved ${formatTime(meeting.retrieved_at)}</div>
    ${sourceUrl !== '#' ? `<a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">View Fed source</a>` : ''}
  </article>`;
}

function officialIndicatorCard(indicator) {
  const amount = indicator.value == null
    ? 'Unavailable'
    : `${formatNumber(indicator.value, 3)} ${indicator.unit || ''}`.trim();
  const prior = indicator.previous_period_value == null
    ? 'Prior period unavailable'
    : `Prior period (${indicator.previous_reference_period || 'unknown'}): ${formatNumber(indicator.previous_period_value, 3)}`;
  const sourceUrl = safeExternalUrl(indicator.source_url);
  return `<article class="card feed-card">
    <div class="feed-card-head"><strong>${escapeHtml(indicator.indicator || indicator.series)}</strong>${statusBadge(indicator.status)}</div>
    <div class="feed-value">${escapeHtml(amount)}</div>
    <div class="feed-meta">Reference period: ${escapeHtml(indicator.reference_period || 'Unavailable')} · ${escapeHtml(indicator.frequency || '')}</div>
    <div class="feed-meta">${escapeHtml(indicator.provider || 'Official source')} · ${formatTime(indicator.retrieved_at)}</div>
    <div class="feed-meta">${escapeHtml(indicator.verification_status === 'verified' ? 'Official publisher' : 'Not verified')}</div>
    <div class="feed-meta">${escapeHtml(prior)}</div>
    ${sourceUrl !== '#' ? `<a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">View official source</a>` : ''}
    ${indicator.message ? `<p class="feed-error">${escapeHtml(indicator.message)}</p>` : ''}
  </article>`;
}

function renderDevelopments(developments, providers = {}) {
  const target = $('#latestDevelopments');
  if (!target) return;
  const feedsAvailable = providers.federal_reserve === 'live' || providers.news === 'live';
  const emptyMessage = feedsAvailable
    ? 'No recent sourced developments were found in the last 14 days.'
    : 'Development feeds are unavailable. The Federal Reserve feed is public; configure FINNHUB_API_KEY for secondary news discovery.';
  target.innerHTML = developments.length
    ? developments.map(item => `<article class="card feed-card development-card">
      <div class="feed-card-head"><strong>${escapeHtml(item.category.replace(/_/g, ' '))}</strong>
        <span class="data-status">${escapeHtml(item.status.replace(/_/g, ' '))}</span></div>
      <div class="development-title">${escapeHtml(item.title)}</div>
      <p class="feed-meta">${escapeHtml(item.latest_summary || 'No publisher summary was supplied.')}</p>
      <div class="feed-meta">${escapeHtml(item.importance)} importance · ${Number(item.source_count) || 0} source(s) · ${Number(item.material_revision) || 0} material update(s)</div>
      ${item.material_update ? '<div class="feed-meta">New material update from an official publisher.</div>' : ''}
      <div class="feed-meta">Last update ${formatTime(item.last_updated_at)}</div>
      <details class="development-timeline" data-id="${escapeHtml(item.id)}">
        <summary>View event timeline</summary>
        <div class="timeline-items">Open to load source updates.</div>
      </details>
      <button class="btn analyze-development" type="button" data-title="${escapeHtml(item.title)}">Focus analysis</button>
    </article>`).join('')
    : `<div class="empty-state">${escapeHtml(emptyMessage)} Secondary headlines are marked unverified; official updates are identified separately.</div>`;
  target.querySelectorAll('.analyze-development').forEach(button => button.addEventListener('click', () => {
    selectedEvent = button.dataset.title;
    setView('analysis');
  }));
  target.querySelectorAll('.development-timeline').forEach(details => details.addEventListener('toggle', async () => {
    if (!details.open || details.dataset.loaded === 'true' || details.dataset.loading === 'true') return;
    const timeline = $('.timeline-items', details);
    details.dataset.loading = 'true';
    timeline.textContent = 'Loading source timeline…';
    try {
      const event = await apiRequest(`/api/developments/${encodeURIComponent(details.dataset.id)}`);
      timeline.innerHTML = event.updates.length ? event.updates.map(update => {
        const url = safeExternalUrl(update.url);
        const headline = escapeHtml(update.headline);
        return `<article class="timeline-entry">
          <div>${url === '#' ? headline : `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${headline}</a>`}</div>
          <div class="feed-meta">${escapeHtml(update.source)} · ${escapeHtml(update.verification_status)} · ${formatTime(update.published_at || update.retrieved_at)}</div>
          ${update.material_update ? `<div class="feed-meta">Material update: ${escapeHtml(update.material_reason || 'Official source update')}</div>` : ''}
          ${update.summary ? `<p class="feed-meta">${escapeHtml(update.summary)}</p>` : ''}
        </article>`;
      }).join('') : 'No source updates are stored.';
      details.dataset.loaded = 'true';
    } catch (error) {
      timeline.textContent = `Could not load timeline: ${error.message}`;
    } finally {
      details.dataset.loading = 'false';
    }
  }));
}

function attributedEventValue(value, provider, retrievedAt) {
  const attribution = [provider, retrievedAt ? `retrieved ${formatTime(retrievedAt)}` : null]
    .filter(Boolean)
    .join(' · ');
  return `${escapeHtml(value ?? '—')}${attribution ? `<small class="feed-meta">${escapeHtml(attribution)}</small>` : ''}`;
}

function renderLatestAnalysis(report) {
  const target = $('#latestAnalysis');
  if (!report) {
    target.innerHTML = '<p>No analysis has been generated yet.</p><button class="btn primary" type="button" id="firstAnalysis">Generate analysis</button>';
    $('#firstAnalysis').addEventListener('click', () => setView('analysis'));
    return;
  }
  const analysis = report.analysis || {};
  const usd = analysis.usd_bias || { direction: analysis.usd_direction };
  const gold = analysis.gold_bias || { direction: analysis.gold_direction };
  target.innerHTML = `<article class="card report-section">
    <div class="feed-card-head"><h3>${escapeHtml(report.event)}</h3>${statusBadge(analysis.data_status)}</div>
    <p>${escapeHtml(analysis.summary || analysis.economic_explanation || 'No explanation returned.')}</p>
    <div class="insight-row"><span>USD / Gold</span><strong>${escapeHtml(usd.direction || 'mixed')} / ${escapeHtml(gold.direction || 'mixed')}</strong></div>
    <div class="insight-row"><span>Time horizon</span><strong>${escapeHtml(usd.time_horizon || 'Unavailable')} / ${escapeHtml(gold.time_horizon || 'Unavailable')}</strong></div>
    <div class="insight-row"><span>Confidence</span><strong>${escapeHtml(analysis.confidence || 'low')}</strong></div>
    <div class="feed-meta">${escapeHtml(analysis.data_quality?.status || 'unknown')} data quality · ${escapeHtml(analysis.event_status || 'unknown')} event status</div>
    <div class="feed-meta">Generated ${formatTime(report.created_at)}</div>
  </article>`;
}

function calendarView() {
  content.innerHTML = `${pageHead(viewTitles.calendar[0], viewTitles.calendar[1], '<button class="btn" type="button" id="refreshCalendar">Refresh</button>')}
    <div class="calendar-toolbar">
      <select class="filter" id="impactFilter"><option value="">All impacts</option><option value="high">High impact</option><option value="medium">Medium impact</option><option value="low">Low impact</option></select>
      <span class="feed-meta" id="calendarStatus">Loading events…</span>
    </div>
    <article class="card table-scroll"><table class="calendar-table"><thead><tr><th>Date / time</th><th>Country</th><th>Event</th><th>Impact</th><th>Actual</th><th>Forecast</th><th>Previous</th><th>Analysis</th></tr></thead><tbody id="calendarRows"></tbody></table></article>`;
  $('#refreshCalendar').addEventListener('click', loadCalendar);
  $('#impactFilter').addEventListener('change', loadCalendar);
  loadCalendar();
}

async function loadCalendar() {
  const rows = $('#calendarRows');
  const status = $('#calendarStatus');
  if (!rows || !status) return;
  rows.innerHTML = '<tr><td colspan="8">Loading calendar events…</td></tr>';
  const impact = $('#impactFilter').value;
  try {
    const params = new URLSearchParams();
    if (impact) params.set('impact', impact);
    const data = await apiRequest(`/api/calendar?${params.toString()}`);
    status.textContent = data.status === 'live'
      ? `Live feed · ${data.events.length} event(s) · retrieved ${formatTime(data.retrieved_at)}`
      : `${data.message || 'Calendar feed unavailable.'} Add FMP_API_KEY to backend/.env and restart the API.`;
    rows.innerHTML = data.events.length ? data.events.map((event, index) => `<tr>
      <td class="time-cell">${formatTime(event.date)}</td>
      <td><span class="currency">${escapeHtml(event.country)}</span></td>
      <td><strong>${escapeHtml(event.event)}</strong></td>
      <td><span class="event-status">${escapeHtml(event.impact)}</span></td>
      <td>${attributedEventValue(event.actual, event.actual_provider, event.retrieved_at)}</td>
      <td>${attributedEventValue(event.forecast, event.forecast_provider, event.retrieved_at)}</td>
      <td>${attributedEventValue(event.previous, event.previous_provider, event.retrieved_at)}</td>
      <td><button class="btn analyze-event" type="button" data-event-index="${index}">Analyze</button></td>
    </tr>`).join('') : '<tr><td colspan="8">No events available for this date range.</td></tr>';
    rows.querySelectorAll('.analyze-event').forEach(button => button.addEventListener('click', () => {
      selectedEvent = data.events[Number(button.dataset.eventIndex)].event;
      setView('analysis');
    }));
  } catch (error) {
    status.textContent = `Calendar request failed: ${error.message}`;
    rows.innerHTML = '<tr><td colspan="8">Calendar data unavailable.</td></tr>';
  }
}

function analysisView() {
  content.innerHTML = `${pageHead(viewTitles.analysis[0], viewTitles.analysis[1])}
    <article class="card analysis-controls">
      <label for="analysisEvent">Event to focus on</label>
      <input id="analysisEvent" maxlength="120" value="${escapeHtml(selectedEvent || '')}" placeholder="Optional, e.g. Nonfarm Payrolls">
      <p class="feed-meta">Enter an event name, not a custom prompt. The backend retrieves current provider feeds, sends only returned data to Groq, and saves a validated report. Names not matched to a provider calendar remain unverified. Missing feeds stay unavailable; no sample figures are used.</p>
      <button class="btn primary" type="button" id="generateAnalysis">Generate analysis</button>
      <div id="analysisStatus" role="status"></div>
    </article>
    <div id="analysisResult">${latestAnalysis ? analysisMarkup(latestAnalysis) : '<div class="empty-state">No new analysis generated in this session.</div>'}</div>`;
  $('#generateAnalysis').addEventListener('click', generateAnalysis);
}

async function generateAnalysis(event) {
  const button = event.currentTarget;
  const status = $('#analysisStatus');
  button.disabled = true;
  button.textContent = 'Retrieving data and analysing…';
  status.textContent = 'Fetching configured provider feeds and asking Groq to interpret available facts…';
  try {
    latestAnalysis = await apiRequest('/api/analysis/generate', {
      method: 'POST',
      body: JSON.stringify({ event: $('#analysisEvent').value.trim() || null })
    });
    selectedEvent = $('#analysisEvent').value.trim() || null;
    $('#analysisResult').innerHTML = analysisMarkup(latestAnalysis);
    status.textContent = 'Analysis saved to history.';
  } catch (error) {
    status.textContent = `Analysis failed: ${error.message}`;
  } finally {
    button.disabled = false;
    button.textContent = 'Generate analysis';
  }
}

function analysisMarkup(analysis) {
  const list = (items) => items?.length
    ? `<ul>${items.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
    : '<p class="feed-meta">No evidence available.</p>';
  const confirmations = analysis.market_confirmation || {};
  const usdBias = analysis.usd_bias || {
    direction: analysis.usd_direction,
    confidence: analysis.confidence,
    time_horizon: 'not available',
    supporting_evidence: analysis.supporting_evidence,
    contradicting_evidence: analysis.contradicting_evidence,
    confirmation_conditions: [],
    invalidation_conditions: []
  };
  const goldBias = analysis.gold_bias || {
    direction: analysis.gold_direction,
    confidence: analysis.confidence,
    time_horizon: 'not available',
    supporting_evidence: analysis.supporting_evidence,
    contradicting_evidence: analysis.contradicting_evidence,
    confirmation_conditions: [],
    invalidation_conditions: []
  };
  const dataQuality = analysis.data_quality || { status: 'unavailable', missing_data: [], warnings: [] };
  const snapshot = analysis.source_snapshot || {};
  const snapshotItems = [
    ...(snapshot.official_economic_data || []).map(item => {
      const value = item.value == null ? 'Unavailable' : `${formatNumber(item.value)} ${item.unit || ''}`.trim();
      const source = safeExternalUrl(item.source_url);
      const label = escapeHtml(item.indicator || item.series_id || 'Official observation');
      return `<li>${source === '#' ? label : `<a href="${escapeHtml(source)}" target="_blank" rel="noopener noreferrer">${label}</a>`}: ${escapeHtml(value)} · ${escapeHtml(item.reference_period || 'Period unavailable')} · retrieved ${formatTime(item.retrieved_at)}</li>`;
    }),
    ...(snapshot.market_quotes || []).map(item =>
      `<li>${escapeHtml(item.symbol)}: ${formatNumber(item.value)} · ${escapeHtml(item.provider || 'Market feed')} · ${formatTime(item.timestamp)}</li>`
    ),
    ...(snapshot.treasury_yields || []).map(item =>
      `<li>${escapeHtml(item.series)}: ${formatNumber(item.value)} ${escapeHtml(item.unit || '')} · ${escapeHtml(item.timestamp || 'Date unavailable')}</li>`
    ),
    ...(snapshot.calendar_events || []).map(item =>
      `<li>${escapeHtml(item.event)} · ${escapeHtml(item.date || 'Date unavailable')} · actual ${escapeHtml(item.actual ?? 'unavailable')}, forecast ${escapeHtml(item.forecast ?? 'unavailable')}, previous ${escapeHtml(item.previous ?? 'unavailable')}</li>`
    ),
    ...(snapshot.news_references || []).map(item => {
      const url = safeExternalUrl(item.url);
      const title = escapeHtml(item.headline || 'News reference');
      return `<li>${url === '#' ? title : `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${title}</a>`} · ${escapeHtml(item.source || 'Source unavailable')} · ${formatTime(item.published_at)}</li>`;
    }),
    ...(snapshot.federal_reserve_updates || []).map(item => {
      const url = safeExternalUrl(item.url);
      const title = escapeHtml(item.headline || 'Federal Reserve update');
      return `<li>${url === '#' ? title : `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${title}</a>`} · Official publisher · ${formatTime(item.published_at)}</li>`;
    }),
    ...(snapshot.fomc_meetings || []).map(item =>
      `<li>FOMC ${escapeHtml(item.status || 'meeting')} · ${escapeHtml(item.meeting_start || '')} to ${escapeHtml(item.meeting_end || '')} · official schedule · date only</li>`
    ),
    ...(snapshot.event_developments || []).map(item =>
      `<li>${escapeHtml(item.title)} · ${escapeHtml(item.category)} · ${escapeHtml(item.status)} · ${Number(item.source_count) || 0} source(s)</li>`
    ),
    ...(snapshot.cftc_gold_positioning ? [snapshot.cftc_gold_positioning].map(item =>
      `<li>CFTC gold managed-money net ${formatNumber(item.managed_money_net, 0)} · report ${escapeHtml(item.report_date || 'unavailable')} · retrieved ${formatTime(item.retrieved_at)}</li>`
    ) : [])
  ];
  const snapshotMarkup = snapshotItems.length
    ? `<details class="card report-section"><summary>Source data snapshot (${snapshotItems.length})</summary><ul>${snapshotItems.join('')}</ul></details>`
    : '';
  const sources = analysis.sources?.length
    ? analysis.sources.map(source => `<li><a href="${escapeHtml(safeExternalUrl(source.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(source.provider)}</a> · ${escapeHtml(source.source_type || 'source type unavailable')} · ${escapeHtml(source.status)} · ${formatTime(source.retrieved_at)}</li>`).join('')
    : '<li>No provider sources attached.</li>';
  const scenarioMarkup = analysis.scenarios?.length
    ? `<ul>${analysis.scenarios.map(item => `<li><strong>${escapeHtml(item.scenario)}</strong>: ${escapeHtml(item.conditions)} USD ${escapeHtml(item.usd_direction)}, Gold ${escapeHtml(item.gold_direction)}. ${escapeHtml(item.implications)}</li>`).join('')}</ul>`
    : '<p class="feed-meta">No conditional scenarios supplied.</p>';
  const analysisTitle = analysis.event_title || analysis.event || 'Current macro conditions';
  const biasChangeMarkup = analysis.bias_change
    ? `<article class="card report-section"><h3>Bias version ${Number(analysis.analysis_version) || 1}</h3>
      <p>${analysis.bias_change.changed ? 'Directional bias changed.' : 'No directional bias change.'} ${escapeHtml(analysis.bias_change.reason || '')}</p>
      ${analysis.bias_change.changed ? `<div class="feed-meta">USD ${escapeHtml(analysis.bias_change.from?.usd || '—')} → ${escapeHtml(analysis.bias_change.to?.usd || '—')} · Gold ${escapeHtml(analysis.bias_change.from?.gold || '—')} → ${escapeHtml(analysis.bias_change.to?.gold || '—')}</div>` : ''}
    </article>`
    : '';
  return `<section class="bias-grid">
    <article class="card bias-card"><div class="card-label">USD direction</div><div class="bias-value"><span class="bias-name ${biasClass(usdBias.direction)}">${escapeHtml(usdBias.direction)}</span></div><div class="feed-meta">${escapeHtml(usdBias.time_horizon)} · ${escapeHtml(usdBias.confidence)} confidence</div></article>
    <article class="card bias-card"><div class="card-label">Gold direction</div><div class="bias-value"><span class="bias-name ${biasClass(goldBias.direction)}">${escapeHtml(goldBias.direction)}</span></div><div class="feed-meta">${escapeHtml(goldBias.time_horizon)} · ${escapeHtml(goldBias.confidence)} confidence</div></article>
    <article class="card bias-card"><div class="card-label">Confidence</div><div class="bias-value"><span class="bias-name">${escapeHtml(analysis.confidence)}</span></div></article>
  </section>
  <article class="card report-section"><div class="feed-card-head"><h3>${escapeHtml(analysisTitle)}</h3><span class="data-status">${escapeHtml(analysis.event_status || 'unknown')} · ${escapeHtml(analysis.event_importance || 'unknown')} importance</span></div><p>${escapeHtml(analysis.summary || analysis.economic_explanation)}</p><p class="feed-meta">Category: ${escapeHtml(analysis.event_category || 'unknown')} · ${analysis.is_new_update ? 'Material update' : 'No material update detected'} · updated ${formatTime(analysis.last_updated || analysis.analysis_timestamp)}</p></article>
  ${biasChangeMarkup}
  <section class="report-grid">
    <article class="card report-section"><h3>Confirmed facts</h3>${list(analysis.confirmed_facts)}</article>
    <article class="card report-section"><h3>Unverified claims</h3>${list(analysis.unconfirmed_claims)}</article>
    <article class="card report-section"><h3>What changed</h3>${list(analysis.what_changed)}</article>
    <article class="card report-section"><h3>Economic implications</h3>${list(analysis.economic_implications)}</article>
    <article class="card report-section"><h3>What may already be priced in</h3><p>${escapeHtml(analysis.market_priced_in || 'Insufficient evidence to assess.')}</p></article>
    <article class="card report-section"><h3>USD evidence</h3><h4>Supporting</h4>${list(usdBias.supporting_evidence)}<h4>Contradicting</h4>${list(usdBias.contradicting_evidence)}</article>
    <article class="card report-section"><h3>Gold evidence</h3><h4>Supporting</h4>${list(goldBias.supporting_evidence)}<h4>Contradicting</h4>${list(goldBias.contradicting_evidence)}</article>
    <article class="card report-section"><h3>Market confirmation</h3><ul>${Object.entries(confirmations).map(([name, value]) => `<li>${escapeHtml(name)}: ${escapeHtml(value)}</li>`).join('') || '<li>Unavailable</li>'}</ul></article>
    <article class="card report-section"><h3>USD confirmation conditions</h3>${list(usdBias.confirmation_conditions)}</article>
    <article class="card report-section"><h3>Gold confirmation conditions</h3>${list(goldBias.confirmation_conditions)}</article>
    <article class="card report-section"><h3>USD invalidation conditions</h3>${list(usdBias.invalidation_conditions)}</article>
    <article class="card report-section"><h3>Gold invalidation conditions</h3>${list(goldBias.invalidation_conditions)}</article>
    <article class="card report-section"><h3>Conditional scenarios</h3>${scenarioMarkup}</article>
    <article class="card report-section"><h3>What to watch next</h3>${list(analysis.next_things_to_watch || analysis.watch_next)}</article>
    <article class="card report-section"><h3>Data quality · ${escapeHtml(dataQuality.status)}</h3><h4>Missing data</h4>${list(dataQuality.missing_data)}<h4>Warnings</h4>${list(dataQuality.warnings)}</article>
    <article class="card report-section"><h3>Sources and model</h3><ul>${sources}</ul><p class="feed-meta">Model: ${escapeHtml(analysis.model)} · Prompt: ${escapeHtml(analysis.prompt_version)} · ${formatTime(analysis.analysis_timestamp)}</p></article>
  </section>${snapshotMarkup}`;
}

function biasClass(direction) {
  if (direction === 'bullish') return 'bullish';
  if (direction === 'bearish') return 'bearish';
  return 'neutral';
}

function historyView() {
  content.innerHTML = `${pageHead(viewTitles.history[0], viewTitles.history[1], '<button class="btn" type="button" id="refreshHistory">Refresh</button>')}
    <div id="historyStatus" class="method-note">Loading saved analyses…</div>
    <div id="historyList" class="history-list"></div>`;
  $('#refreshHistory').addEventListener('click', loadHistory);
  loadHistory();
}

async function loadHistory() {
  const target = $('#historyList');
  const status = $('#historyStatus');
  if (!target || !status) return;
  try {
    const result = await apiRequest('/api/reports?limit=100&ai_only=true');
    status.textContent = `${result.reports.length} saved report(s).`;
    target.innerHTML = result.reports.length ? result.reports.map(report => {
      const analysis = report.analysis || {};
      const usd = analysis.usd_bias?.direction || analysis.usd_direction || '—';
      const gold = analysis.gold_bias?.direction || analysis.gold_direction || '—';
      return `<details class="card history-item">
        <summary><span>${escapeHtml(report.event)} · v${Number(analysis.analysis_version) || 1}</span><span>${escapeHtml(usd)} USD / ${escapeHtml(gold)} Gold</span><span>${formatTime(report.created_at)}</span></summary>
        <div class="history-detail">${analysisMarkup(analysis)}</div>
      </details>`;
    }).join('') : '<div class="empty-state">No saved analyses yet. Generate an analysis to create your first report.</div>';
  } catch (error) {
    status.textContent = `Could not load analysis history: ${error.message}`;
    target.innerHTML = '';
  }
}

function setView(view) {
  const selected = viewTitles[view] ? view : 'dashboard';
  navItems.forEach(button => button.classList.toggle('active', button.dataset.view === selected));
  const render = {
    dashboard: dashboardView,
    calendar: calendarView,
    analysis: analysisView,
    history: historyView
  };
  render[selected]();
  $('#sidebar').classList.remove('open');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

navItems.forEach(button => button.addEventListener('click', () => setView(button.dataset.view)));
$('#mobileMenu').addEventListener('click', () => $('#sidebar').classList.toggle('open'));
const searchModal = $('#searchModal');
$('#searchButton').addEventListener('click', () => {
  searchModal.classList.add('open');
  searchModal.setAttribute('aria-hidden', 'false');
  setTimeout(() => $('#globalSearch').focus(), 50);
});
function closeSearch() {
  searchModal.classList.remove('open');
  searchModal.setAttribute('aria-hidden', 'true');
}
$('#closeSearch').addEventListener('click', closeSearch);
searchModal.addEventListener('click', event => {
  if (event.target === searchModal) closeSearch();
});
document.querySelectorAll('.search-results button').forEach(button => button.addEventListener('click', () => {
  closeSearch();
  setView(button.dataset.view);
}));
document.addEventListener('keydown', event => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    $('#searchButton').click();
  }
  if (event.key === 'Escape') closeSearch();
});

updateProviderStatus();
setView('dashboard');
