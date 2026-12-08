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
  return 'Unavailable';
}

function statusBadge(status) {
  return `<span class="data-status ${status === 'live' ? 'is-live' : status === 'delayed' ? 'is-delayed' : ''}">${stateLabel(status)}</span>`;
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
    renderNextEvent(dashboard.next_high_impact_event, dashboard.providers?.calendar);
    renderNews(dashboard.latest_news || [], dashboard.providers?.news);
    renderCurrentBias(dashboard.latest_analysis);
    renderLatestAnalysis(dashboard.latest_analysis);
    renderProviderSummary(providerResult.providers, providerResult.storage);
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
  target.innerHTML = [
    ['USD fundamental bias', analysis.usd_direction],
    ['Gold fundamental bias', analysis.gold_direction],
    ['Latest AI confidence', analysis.confidence]
  ].map(([label, value]) => `<article class="card bias-card">
    <div class="card-label">${escapeHtml(label)}</div>
    <div class="bias-value"><span class="bias-name ${biasClass(value)}">${escapeHtml(value || 'Unavailable')}</span></div>
    <div class="feed-meta">${statusLabel(analysis.data_status)} · ${formatTime(report.created_at)}</div>
  </article>`).join('');
}

function statusLabel(status) {
  return status === 'live' ? 'Live data' : status === 'delayed' ? 'Delayed data' : 'Unavailable data';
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

function renderNews(articles, providerState) {
  const target = $('#latestNews');
  if (!articles.length) {
    target.innerHTML = `<p>No news articles are available.</p>${statusBadge(providerState)}`
      + (providerState === 'unavailable' ? '<p class="feed-meta">Configure FINNHUB_API_KEY in backend/.env.</p>' : '');
    return;
  }
  target.innerHTML = articles.slice(0, 5).map(article => `<article class="news-item">
    <a href="${escapeHtml(safeExternalUrl(article.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(article.headline)}</a>
    <p>${escapeHtml(article.source || 'Finnhub')} · ${formatTime(article.published_at)}</p>
  </article>`).join('');
}

function renderProviderSummary(providers = {}, storage = 'Unknown') {
  const labels = {
    market: 'Twelve Data · prices/candles',
    calendar: 'Financial Modeling Prep · calendar',
    news: 'Finnhub · market news',
    yields: 'FRED · Treasury yields'
  };
  $('#providerSummary').innerHTML = Object.entries(labels).map(([key, label]) => `
    <div class="provider-row"><span>${label}</span>${statusBadge(providers[key])}</div>
  `).join('') + `<div class="provider-row"><span>Analysis history storage</span><strong>${escapeHtml(storage)}</strong></div>`;
}

function renderLatestAnalysis(report) {
  const target = $('#latestAnalysis');
  if (!report) {
    target.innerHTML = '<p>No analysis has been generated yet.</p><button class="btn primary" type="button" id="firstAnalysis">Generate analysis</button>';
    $('#firstAnalysis').addEventListener('click', () => setView('analysis'));
    return;
  }
  const analysis = report.analysis || {};
  target.innerHTML = `<article class="card report-section">
    <div class="feed-card-head"><h3>${escapeHtml(report.event)}</h3>${statusBadge(analysis.data_status)}</div>
    <p>${escapeHtml(analysis.economic_explanation || 'No explanation returned.')}</p>
    <div class="insight-row"><span>USD / Gold</span><strong>${escapeHtml(analysis.usd_direction || 'mixed')} / ${escapeHtml(analysis.gold_direction || 'mixed')}</strong></div>
    <div class="insight-row"><span>Confidence</span><strong>${escapeHtml(analysis.confidence || 'low')}</strong></div>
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
      <td>${escapeHtml(event.actual ?? '—')}</td>
      <td>${escapeHtml(event.forecast ?? '—')}</td>
      <td>${escapeHtml(event.previous ?? '—')}</td>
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
      <p class="feed-meta">The backend retrieves current provider feeds, sends only returned data to Groq, and saves a validated report. Missing feeds stay unavailable; no sample figures are used.</p>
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
  const sources = analysis.sources?.length
    ? analysis.sources.map(source => `<li>${escapeHtml(source.provider)} · ${escapeHtml(source.status)} · ${formatTime(source.retrieved_at)}</li>`).join('')
    : '<li>No provider sources attached.</li>';
  return `<section class="bias-grid">
    <article class="card bias-card"><div class="card-label">USD direction</div><div class="bias-value"><span class="bias-name ${biasClass(analysis.usd_direction)}">${escapeHtml(analysis.usd_direction)}</span></div></article>
    <article class="card bias-card"><div class="card-label">Gold direction</div><div class="bias-value"><span class="bias-name ${biasClass(analysis.gold_direction)}">${escapeHtml(analysis.gold_direction)}</span></div></article>
    <article class="card bias-card"><div class="card-label">Confidence</div><div class="bias-value"><span class="bias-name">${escapeHtml(analysis.confidence)}</span></div></article>
  </section>
  <section class="report-grid">
    <article class="card report-section"><h3>Economic explanation</h3><p>${escapeHtml(analysis.economic_explanation)}</p></article>
    <article class="card report-section"><h3>Supporting evidence</h3>${list(analysis.supporting_evidence)}</article>
    <article class="card report-section"><h3>Contradicting evidence</h3>${list(analysis.contradicting_evidence)}</article>
    <article class="card report-section"><h3>Market confirmation</h3><ul>${Object.entries(confirmations).map(([name, value]) => `<li>${escapeHtml(name)}: ${escapeHtml(value)}</li>`).join('') || '<li>Unavailable</li>'}</ul></article>
    <article class="card report-section"><h3>What to watch next</h3>${list(analysis.watch_next)}</article>
    <article class="card report-section"><h3>Invalidation</h3><p>${escapeHtml(analysis.invalidation)}</p></article>
    <article class="card report-section"><h3>Sources and model</h3><ul>${sources}</ul><p class="feed-meta">Model: ${escapeHtml(analysis.model)} · Prompt: ${escapeHtml(analysis.prompt_version)} · ${formatTime(analysis.analysis_timestamp)}</p></article>
  </section>`;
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
      return `<details class="card history-item">
        <summary><span>${escapeHtml(report.event)}</span><span>${escapeHtml(analysis.usd_direction || '—')} USD / ${escapeHtml(analysis.gold_direction || '—')} Gold</span><span>${formatTime(report.created_at)}</span></summary>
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
