import { useEffect, useMemo, useState } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, BarChart3, BrainCircuit, ChevronDown, CircleHelp, Clock3, Database, FlaskConical, Gauge, LayoutDashboard, LineChart, Menu, Newspaper, PanelLeftClose, RefreshCw, Search, Settings, ShieldCheck, Sparkles, Wallet, X } from 'lucide-react'
import './styles.css'
import PortfolioPanel from './PortfolioPanel'

const API = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '')
type Stock = { symbol: string; name?: string | null; exchange: string; currency: string; provider: string }
type Bar = { timestamp: string; open: number; high: number; low: number; close: number; volume: number }
type History = { symbol: string; exchange: string; currency: string; interval: string; data_status: string | null; provider: string | null; count: number; data: Bar[] }
type Indicator = { latest: Record<string, number | string | null>; data_status: string; provider: string; count: number }
type NavItem = { label: string; icon: typeof LayoutDashboard; group: string }
const navigation: NavItem[] = [
  { label: 'Overview', icon: LayoutDashboard, group: 'WORKSPACE' },
  { label: 'Daily opportunities', icon: Sparkles, group: 'WORKSPACE' },
  { label: 'Stock explorer', icon: Search, group: 'WORKSPACE' },
  { label: 'Technical analysis', icon: LineChart, group: 'RESEARCH' },
  { label: 'AI predictions', icon: Sparkles, group: 'RESEARCH' },
  { label: 'Model laboratory', icon: FlaskConical, group: 'RESEARCH' },
  { label: 'Backtesting', icon: BarChart3, group: 'RESEARCH' },
  { label: 'Portfolio', icon: Wallet, group: 'TOOLS' },
  { label: 'News & sentiment', icon: Newspaper, group: 'TOOLS' },
  { label: 'AI assistant', icon: BrainCircuit, group: 'TOOLS' },
]
const money = (value: number, currency = 'INR') => new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(value)
const compact = (value: number) => new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(value)

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...(localStorage.getItem('stockmind_access_token') ? { Authorization: `Bearer ${localStorage.getItem('stockmind_access_token')}` } : {}), ...(init?.headers || {}) } })
  const body = await response.json().catch(() => ({}))
  if (response.status === 401 && localStorage.getItem('stockmind_access_token') && !path.startsWith('/auth/login') && !path.startsWith('/auth/register')) { localStorage.removeItem('stockmind_access_token'); localStorage.removeItem('stockmind_assistant_conversation'); window.location.reload() }
  if (!response.ok) throw new Error(body.detail || `API request failed (${response.status})`)
  return body as T
}

export default function App() {
  const [authToken, setAuthToken] = useState(localStorage.getItem('stockmind_access_token'))
  if (!authToken) return <AuthPanel onAuthenticated={(token) => { localStorage.setItem('stockmind_access_token', token); setAuthToken(token) }} />
  return <AuthenticatedApp onSignOut={() => { localStorage.removeItem('stockmind_access_token'); localStorage.removeItem('stockmind_assistant_conversation'); setAuthToken(null) }} />
}

function AuthenticatedApp({onSignOut}:{onSignOut:()=>void}) {
  const [page, setPage] = useState('Overview')
  const [stocks, setStocks] = useState<Stock[]>([])
  const [symbol, setSymbol] = useState('')
  const [exchange, setExchange] = useState('NSE')
  const [search, setSearch] = useState('')
  const [history, setHistory] = useState<History | null>(null)
  const [indicators, setIndicators] = useState<Indicator | null>(null)
  const [health, setHealth] = useState<'checking' | 'online' | 'offline'>('checking')
  const [busy, setBusy] = useState(false)
  const [syncBusy, setSyncBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [prediction, setPrediction] = useState<Record<string, unknown> | null>(null)
  const [signal, setSignal] = useState<Record<string, unknown> | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const loadStocks = async () => {
    try {
      const result = await api<Stock[]>('/market/stocks')
      setStocks(result)
      if (!symbol && result.length) { setSymbol(result[0].symbol); setExchange(result[0].exchange) }
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load stocks') }
  }
  const loadStockData = async (selected = symbol, market = exchange) => {
    if (!selected) return
    setBusy(true); setError(''); setPrediction(null); setSignal(null)
    try {
      const [h, i] = await Promise.all([
        api<History>(`/market/stocks/${encodeURIComponent(selected)}/history?exchange=${market}&interval=1d&limit=500`),
        api<Indicator>(`/market/stocks/${encodeURIComponent(selected)}/indicators?exchange=${market}&interval=1d&limit=500`),
      ])
      setHistory(h); setIndicators(i)
    } catch (e) { setHistory(null); setIndicators(null); setError(e instanceof Error ? e.message : 'Unable to load stock data') }
    finally { setBusy(false) }
  }
  useEffect(() => {
    api('/health').then(() => setHealth('online')).catch(() => setHealth('offline'))
    loadStocks()
  }, [])
  useEffect(() => { if (symbol) loadStockData(symbol, exchange) }, [symbol, exchange])

  const filteredStocks = useMemo(() => stocks.filter(s => `${s.symbol} ${s.name || ''} ${s.exchange}`.toLowerCase().includes(search.toLowerCase())), [stocks, search])
  const latest = history?.data.at(-1)
  const previous = history?.data.at(-2)
  const change = latest && previous ? latest.close - previous.close : null
  const changePct = change !== null && previous?.close ? change / previous.close * 100 : null
  const chartData = useMemo(() => history?.data.map(b => ({ ...b, label: new Date(b.timestamp).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }) })) || [], [history])

  const syncStock = async () => {
    if (!symbol) return
    setSyncBusy(true); setError(''); setNotice('')
    try {
      const result = await api<{ count?: number; provider?: string; data_status?: string }>(`/market/sync?symbol=${encodeURIComponent(symbol)}&exchange=${exchange}&period=2y&interval=1d`, { method: 'POST' })
      setNotice(`Historical sync completed${result.count ? ` · ${result.count} records` : ''}.`)
      await loadStocks(); await loadStockData(symbol, exchange)
    } catch (e) { setError(e instanceof Error ? e.message : 'Market data sync failed') }
    finally { setSyncBusy(false) }
  }
  const runPrediction = async () => {
    setBusy(true); setError(''); setPrediction(null)
    try { setPrediction(await api('/models/predict', { method: 'POST', body: JSON.stringify({ symbol, exchange, interval: '1d', horizon: 5 }) })) }
    catch (e) { setError(e instanceof Error ? e.message : 'Prediction unavailable') }
    finally { setBusy(false) }
  }
  const runSignal = async () => {
    setBusy(true); setError(''); setSignal(null)
    try { setSignal(await api('/signals/generate', { method: 'POST', body: JSON.stringify({ symbol, exchange, interval: '1d', horizon: 5, min_risk_reward: 1.5 }) })) }
    catch (e) { setError(e instanceof Error ? e.message : 'Signal unavailable') }
    finally { setBusy(false) }
  }

  const selectPage = (label: string) => { setPage(label); setSidebarOpen(false); setError(''); setNotice('') }
  const groups = [...new Set(navigation.map(n => n.group))]

  return <div className="app-shell">
    {sidebarOpen && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setSidebarOpen(false)} />}
    <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <div className="brand-row"><div className="brand-icon">S</div><div><div className="brand-name">StockMind<span> AI</span></div><div className="brand-sub">MARKET INTELLIGENCE</div></div><button className="icon-button sidebar-close" onClick={() => setSidebarOpen(false)}><X size={18}/></button></div>
      <div className="workspace-chip"><span className="workspace-avatar">B</span><span><b>Research workspace</b><small>Personal environment</small></span><ChevronDown size={14}/></div>
      <nav>{groups.map(group => <div className="nav-group" key={group}><div className="nav-caption">{group}</div>{navigation.filter(n => n.group === group).map(item => { const Icon = item.icon; return <button key={item.label} onClick={() => selectPage(item.label)} className={`nav-link ${page === item.label ? 'selected' : ''}`}><Icon size={17}/><span>{item.label}</span>{item.label === 'AI predictions' && <i className="nav-tag">ML</i>}</button> })}</div>)}</nav>
      <div className="sidebar-bottom"><div className="data-connection"><span className={`connection-dot ${health}`}/><div><b>Backend {health === 'online' ? 'connected' : health === 'offline' ? 'offline' : 'checking'}</b><small>{health === 'online' ? 'API responding' : 'FastAPI service'}</small></div></div><div className="sidebar-legal">Research tools only · No trade execution</div></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="icon-button menu-button" onClick={() => setSidebarOpen(true)}><Menu size={20}/></button><div><div className="breadcrumb">STOCKMIND <span>/</span> WORKSPACE</div><h1>{page}</h1></div></div><div className="topbar-actions"><div className="market-status"><span className={`connection-dot ${health}`}/>{health === 'online' ? 'API ONLINE' : health === 'offline' ? 'API OFFLINE' : 'CONNECTING'}</div><button className="icon-button" title="Settings" onClick={() => selectPage('Settings')}><Settings size={18}/></button><div className="user-avatar">B</div></div></header>

      {(error || notice) && <div className={`alert ${error ? 'alert-error' : 'alert-success'}`}><span>{error || notice}</span><button onClick={() => { setError(''); setNotice('') }}><X size={15}/></button></div>}

      {page === 'Overview' && <>
        <section className="welcome-row"><div><div className="eyebrow">SATURDAY, 12 DECEMBER 2026 · RESEARCH TERMINAL</div><h2>Market overview</h2><p>Understand the market with data-backed analysis, not guesswork.</p></div><button className="button button-secondary" onClick={() => { loadStocks(); if (symbol) loadStockData() }}><RefreshCw size={15}/> Refresh data</button></section>
        <div className="callout"><div className="callout-icon"><ShieldCheck size={19}/></div><div><b>Data integrity first</b><p>Only prices stored by your configured market-data provider are displayed. Historical or delayed data is never labelled as real-time.</p></div><span className="callout-status">{history?.data_status?.toUpperCase() || 'AWAITING DATA'}</span></div>
        <section className="metric-grid">
          <Metric label="REFERENCE PRICE" value={latest ? money(latest.close, history?.currency || 'INR') : '—'} detail={latest ? `Last stored close · ${new Date(latest.timestamp).toLocaleDateString()}` : 'Sync historical data to begin'} icon={Activity}/>
          <Metric label="DAILY CHANGE" value={changePct === null ? '—' : `${changePct >= 0 ? '+' : ''}${changePct.toFixed(2)}%`} detail={change === null ? 'Requires at least two bars' : `${change >= 0 ? '+' : ''}${money(change, history?.currency || 'INR')} vs previous close`} tone={changePct === null ? '' : changePct >= 0 ? 'positive' : 'negative'} icon={Gauge}/>
          <Metric label="HISTORICAL OBSERVATIONS" value={history ? history.count.toLocaleString('en-IN') : '—'} detail={history ? `${history.interval} bars · ${history.provider || 'Provider unknown'}` : 'No stored OHLCV data'} icon={Database}/>
          <Metric label="MODEL STATUS" value="Not verified" detail="Train and evaluate a model first" icon={BrainCircuit}/>
        </section>
        <section className="dashboard-grid"><div className="surface chart-surface"><div className="surface-heading"><div><div className="eyebrow">PRICE PERFORMANCE</div><h3>{symbol || 'Select a stock'} <span className="exchange-pill">{exchange}</span></h3></div><div className="chart-tools"><span className="period-pill active">1D bars</span><button className="icon-button" onClick={() => loadStockData()} title="Reload chart"><RefreshCw size={15}/></button></div></div>{chartData.length ? <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={chartData} margin={{ top: 12, right: 8, left: 0, bottom: 0 }}><defs><linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#31d6a2" stopOpacity={0.24}/><stop offset="95%" stopColor="#31d6a2" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#1d2a3d" vertical={false}/><XAxis dataKey="label" tick={{ fill: '#72839c', fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={35}/><YAxis domain={['auto','auto']} orientation="right" tick={{ fill: '#72839c', fontSize: 10 }} axisLine={false} tickLine={false} tickFormatter={v => compact(v)}/><Tooltip contentStyle={{ background: '#111d2d', border: '1px solid #293950', borderRadius: 9, color: '#e8f0fa', fontSize: 12 }} formatter={(v) => [money(Number(v), history?.currency || 'INR'), 'Close']} labelStyle={{ color: '#91a3bb' }}/><Area type="monotone" dataKey="close" stroke="#39d9a7" strokeWidth={2} fill="url(#priceFill)" dot={false} activeDot={{ r: 4, fill: '#39d9a7', stroke: '#0d1725', strokeWidth: 2 }}/></AreaChart></ResponsiveContainer></div> : <EmptyState busy={busy} title="No historical price data" text="Choose a stock and sync historical OHLCV observations to populate this chart."/>}<div className="chart-footer"><span><i className="legend-dot"/> Daily closing price</span><span>{history ? `${history.count} observations` : 'No data'}</span></div></div>
          <div className="surface watch-surface"><div className="surface-heading"><div><div className="eyebrow">DATA UNIVERSE</div><h3>Stored instruments</h3></div><span className="count-badge">{stocks.length}</span></div><div className="search-box"><Search size={15}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search symbol or company"/></div><div className="stock-list">{filteredStocks.slice(0, 8).map(stock => <button className={`stock-row ${symbol === stock.symbol && exchange === stock.exchange ? 'stock-selected' : ''}`} key={`${stock.exchange}-${stock.symbol}`} onClick={() => { setSymbol(stock.symbol); setExchange(stock.exchange) }}><span className="stock-monogram">{stock.symbol.slice(0, 1)}</span><span className="stock-identity"><b>{stock.symbol}</b><small>{stock.name || stock.exchange}</small></span><span className="stock-exchange">{stock.exchange}</span></button>)}{!filteredStocks.length && <div className="empty-small">No stored instruments. Sync one below.</div>}</div><button className="text-button" onClick={() => selectPage('Stock explorer')}>Explore instruments <span>→</span></button></div></section>
        <section className="bottom-grid"><div className="surface"><div className="surface-heading"><div><div className="eyebrow">QUICK RESEARCH</div><h3>Analyze selected instrument</h3></div><LineChart size={18} className="muted-icon"/></div><div className="selected-stock"><div className="selected-symbol">{symbol || '—'}</div><div><b>{history ? `${history.exchange} · ${history.interval}` : 'No instrument selected'}</b><small>{history?.data_status ? `Data classification: ${history.data_status}` : 'Select a stored instrument or sync new data'}</small></div></div><div className="action-row"><button className="button button-primary" onClick={() => selectPage('Technical analysis')} disabled={!history}><Activity size={15}/> Technicals</button><button className="button button-secondary" onClick={() => selectPage('AI predictions')} disabled={!symbol}><Sparkles size={15}/> Forecast</button></div></div><div className="surface integrity-surface"><div className="surface-heading"><div><div className="eyebrow">RESEARCH PRINCIPLES</div><h3>Trust over hype</h3></div><ShieldCheck size={18} className="positive-icon"/></div><ul className="principle-list"><li><span>01</span> Chronological model validation</li><li><span>02</span> No fabricated market observations</li><li><span>03</span> Forecast uncertainty is disclosed</li></ul></div></section>
      </>}

      {page === 'Daily opportunities' && <AutoResearchPanel />}

      {page === 'Stock explorer' && <InstrumentExplorer onAnalyze={(s, ex) => { setSymbol(s); setExchange(ex); selectPage('Technical analysis') }} />}

      {page === 'Technical analysis' && <section className="page-surface"><div className="page-title-row"><div><div className="eyebrow">INDICATOR WORKBENCH</div><h2>Technical analysis</h2><p className="section-desc">Causal indicators calculated from stored OHLCV history. Warm-up values may be unavailable.</p></div><button className="button button-secondary" onClick={() => loadStockData()}><RefreshCw size={15}/> Refresh</button></div><StockPicker symbol={symbol} exchange={exchange} stocks={stocks} onSymbol={setSymbol} onExchange={setExchange}/>{indicators?.latest ? <><div className="indicator-grid">{Object.entries(indicators.latest).filter(([k,v]) => k !== 'timestamp' && typeof v === 'number' && v !== null).map(([key, value]) => <div className="indicator-card" key={key}><small>{key.replaceAll('_',' ').toUpperCase()}</small><b>{Number(value).toFixed(3)}</b></div>)}</div><div className="surface methodology"><ShieldCheck size={17}/><span>{indicators.count} observations · {indicators.provider} · {indicators.data_status}. {" "} {`Values are calculated from past and current bars only.`}</span></div></> : <EmptyState title="Technical indicators unavailable" text={error || 'Select a stock with stored history. Use Stock Explorer to fetch historical data first.'}/>}</section>}

      {page === 'AI predictions' && <section className="page-surface"><div className="eyebrow">QUANTITATIVE FORECASTS</div><h2>AI predictions</h2><p className="section-desc">Forecasts require an eligible, previously evaluated model for this exact instrument and horizon.</p><StockPicker symbol={symbol} exchange={exchange} stocks={stocks} onSymbol={setSymbol} onExchange={setExchange}/><div className="surface run-card"><div className="run-card-icon"><BrainCircuit size={23}/></div><div><b>Five-trading-day return forecast</b><small>Uses the latest eligible artifact registered by the evaluation pipeline. No model is trained implicitly.</small></div><button className="button button-primary" onClick={runPrediction} disabled={!symbol || busy}>{busy ? 'Working…' : 'Generate forecast'}</button></div>{prediction && <ResultPanel title="Forecast result" data={prediction}/>}<div className="disclaimer"><ShieldCheck size={17}/> Model estimates are not profit probabilities, guarantees, or personalized investment advice. Historical performance may not persist.</div></section>}

      {page === 'Model laboratory' && <section className="page-surface"><div className="eyebrow">MODEL GOVERNANCE</div><h2>Model laboratory</h2><p className="section-desc">Inspect available algorithms and their validation history. Availability does not mean a model has been trained or is eligible.</p><ModelLab/><div className="disclaimer"><ShieldCheck size={17}/> Promote models only after reviewing out-of-sample metrics, fold stability, baselines and data coverage.</div></section>}

      {page === 'Backtesting' && <section className="page-surface"><div className="eyebrow">STRATEGY RESEARCH</div><h2>Backtesting</h2><p className="section-desc">Run historical simulations with explicit costs and next-bar execution assumptions.</p><BacktestForm symbol={symbol} exchange={exchange}/></section>}

      {page === 'Portfolio' && <PortfolioPanel stocks={stocks}/>}
      {page === 'News & sentiment' && <NewsPanel symbol={symbol} exchange={exchange} companyName={stocks.find(s => s.symbol === symbol && s.exchange === exchange)?.name || symbol}/>}
      {page === 'AI assistant' && <AssistantPanel stocks={stocks} selectedSymbol={symbol} exchange={exchange}/>}
      {page === 'Settings' && <section className="page-surface"><div className="eyebrow">APPLICATION CONFIGURATION</div><h2>Settings</h2><button className="button button-secondary" onClick={onSignOut}>Sign out</button><p className="section-desc">Connection information for this development environment.</p><div className="surface settings-card"><div><b>Backend API</b><small>{API}</small></div><span className={`status-label ${health}`}>{health.toUpperCase()}</span></div><div className="surface settings-card"><div><b>Market data provider</b><small>Yahoo Finance adapter · historical/prototype use · not guaranteed real-time</small></div><span className="status-label">CONFIGURED</span></div><div className="surface settings-card"><div><b>Trading execution</b><small>Disabled by design. StockMind AI does not place orders.</small></div><span className="status-label">DISABLED</span></div></section>}

      <footer className="app-footer"><span>STOCKMIND AI <i/> FINANCIAL MARKET INTELLIGENCE</span><span>For research and education · Not a broker or execution system</span></footer>
    </main>
  </div>
}


function AutoResearchPanel() {
  const [status, setStatus] = useState<Record<string, any> | null>(null)
  const [signals, setSignals] = useState<Record<string, any>[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const refresh = async () => {
    setLoading(true); setError('')
    try {
      const [s, r] = await Promise.all([
        api<Record<string, any>>('/automation/status'),
        api<{signals: Record<string, any>[]}>(`/signals?limit=100`),
      ])
      setStatus(s); setSignals(r.signals)
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load automated research') }
    finally { setLoading(false) }
  }
  useEffect(() => { void refresh() }, [])
  return <section className="page-surface">
    <div className="page-title-row"><div><div className="eyebrow">AUTOMATED MARKET RESEARCH</div><h2>Daily opportunities</h2><p className="section-desc">StockMind synchronizes its configured watchlist, validates candidate models and publishes research signals automatically.</p></div><button className="button button-secondary" onClick={() => void refresh()}><RefreshCw size={15}/> Refresh</button></div>
    {error && <p className="inline-error">{error}</p>}
    {status && <div className="metric-grid">
      <Metric label="AUTOMATION" value={status.enabled ? 'Enabled' : 'Disabled'} detail={status.running ? 'Scan currently running' : 'Background daily scan'} icon={RefreshCw} tone={status.enabled ? 'positive' : ''}/>
      <Metric label="WATCHLIST" value={String((status.watchlist || []).length)} detail={(status.watchlist || []).map((x:any)=>x.symbol).join(' · ')} icon={Search}/>
      <Metric label="LAST SCAN" value={status.last_completed_at ? new Date(status.last_completed_at).toLocaleDateString() : 'Pending'} detail={status.last_completed_at ? new Date(status.last_completed_at).toLocaleTimeString() : 'First scheduled scan runs shortly after service startup'} icon={Clock3}/>
      <Metric label="LATEST SIGNALS" value={String(signals.length)} detail="Stored research assessments" icon={BarChart3}/>
    </div>}
    {status?.last_result && <div className="surface methodology"><ShieldCheck size={17}/><span>Last scan: {status.last_result.scanned} scanned · {status.last_result.predictions} forecasts · {status.last_result.signals} signals · {status.last_result.rejected_candidates} rejected model candidates.</span></div>}
    <div className="surface table-surface"><div className="surface-heading"><div><div className="eyebrow">LATEST RESEARCH OUTPUT</div><h3>Stock assessments</h3></div><span className="count-badge">{signals.length}</span></div>
      {loading ? <EmptyState busy title="Loading opportunities" text="Retrieving the latest stored assessments."/> : signals.length ? <div className="table-wrap"><table><thead><tr><th>STOCK</th><th>ASSESSMENT</th><th>REFERENCE</th><th>ENTRY RANGE</th><th>STOP LOSS</th><th>TARGET 1</th><th>UPDATED</th></tr></thead><tbody>{signals.map((s,i)=><tr key={String(s.id || i)}><td><b>{s.symbol}</b><small>{s.exchange} · {s.horizon}d</small></td><td><span className={`status-label ${s.classification === 'BUY' ? 'online' : s.classification === 'SELL' ? 'offline' : ''}`}>{s.classification}</span></td><td>{s.reference_price == null ? '—' : Number(s.reference_price).toFixed(2)}</td><td>{s.entry_low == null ? '—' : `${Number(s.entry_low).toFixed(2)} – ${Number(s.entry_high).toFixed(2)}`}</td><td>{s.stop_loss == null ? '—' : Number(s.stop_loss).toFixed(2)}</td><td>{s.target_1 == null ? '—' : Number(s.target_1).toFixed(2)}</td><td>{s.created_at ? new Date(s.created_at).toLocaleString() : '—'}</td></tr>)}</tbody></table></div> : <EmptyState title="No research signals yet" text="The first scheduled scan must complete and at least one candidate model must pass validation. Rejected models will not produce forecasts."/>}
    </div>
    <div className="disclaimer"><ShieldCheck size={17}/> BUY / HOLD / SELL are algorithmic research classifications, not personalized investment advice or guaranteed outcomes. StockMind does not place orders. Market data may be delayed or unavailable.</div>
  </section>
}

function AuthPanel({onAuthenticated}:{onAuthenticated:(token:string)=>void}) {
  const [mode,setMode]=useState<'login'|'register'>('login')
  const [email,setEmail]=useState('')
  const [password,setPassword]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const submit=async()=>{
    setBusy(true);setError('')
    try {
      const result=await api<{access_token:string}>(`/auth/${mode}`,{method:'POST',body:JSON.stringify({email,password})})
      onAuthenticated(result.access_token)
    } catch(e) { setError(e instanceof Error?e.message:'Authentication failed') }
    finally { setBusy(false) }
  }
  return <div className="auth-shell"><div className="auth-card"><div className="brand-mark"><Activity size={22}/></div><div className="eyebrow">STOCKMIND AI · SECURE WORKSPACE</div><h1>{mode==='login'?'Welcome back':'Create your account'}</h1><p>Sign in to access your market research workspace and private portfolio records.</p><label>EMAIL<input type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)}/></label><label>PASSWORD<input type="password" autoComplete={mode==='login'?'current-password':'new-password'} value={password} onChange={e=>setPassword(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')void submit()}}/></label>{mode==='register'&&<small className="form-note">Use at least 12 characters for your password.</small>}{error&&<p className="inline-error">{error}</p>}<button className="button button-primary" disabled={busy||!email||!password|| (mode==='register'&&password.length<12)} onClick={()=>void submit()}>{busy?'Please wait…':mode==='login'?'Sign in':'Create account'}</button><button className="auth-switch" onClick={()=>{setMode(mode==='login'?'register':'login');setError('')}}>{mode==='login'?"New to StockMind? Create an account":"Already registered? Sign in"}</button></div></div>
}

function Metric({ label, value, detail, icon: Icon, tone = '' }: { label: string; value: string; detail: string; icon: typeof Activity; tone?: string }) { return <div className="metric-card"><div className="metric-top"><span>{label}</span><Icon size={17}/></div><strong className={tone}>{value}</strong><small>{detail}</small></div> }
function EmptyState({ title, text, busy = false }: { title: string; text: string; busy?: boolean }) { return <div className="empty-state"><div className="empty-icon">{busy ? <RefreshCw className="spin" size={20}/> : <Database size={20}/>}</div><b>{busy ? 'Loading market data…' : title}</b><p>{text}</p></div> }
function StockPicker({ symbol, exchange, stocks, onSymbol, onExchange }: { symbol: string; exchange: string; stocks: Stock[]; onSymbol: (s:string)=>void; onExchange:(s:string)=>void }) { return <div className="stock-picker"><label>INSTRUMENT<select value={symbol} onChange={e => { const s = stocks.find(x => x.symbol === e.target.value); onSymbol(e.target.value); if (s) onExchange(s.exchange) }}>{stocks.length ? stocks.map(s => <option key={`${s.exchange}-${s.symbol}`} value={s.symbol}>{s.symbol} · {s.exchange}</option>) : <option value="">No stored stocks</option>}</select></label><label>EXCHANGE<select value={exchange} onChange={e => onExchange(e.target.value)}><option>NSE</option><option>BSE</option><option>NYSE</option><option>NASDAQ</option></select></label></div> }
function ResultPanel({ title, data }: { title:string; data:Record<string, unknown> }) { return <div className="surface result-panel"><div className="eyebrow">APPLICATION RESPONSE</div><h3>{title}</h3><pre>{JSON.stringify(data, null, 2)}</pre></div> }
function ModelLab() { const [models,setModels] = useState<string[]>([]); const [history,setHistory] = useState<Record<string,unknown>[]>([]); const [error,setError] = useState(''); useEffect(()=>{ Promise.all([api<{models:string[]}>('/models'),api<{items:Record<string,unknown>[]}>(`/models/history?limit=20`)]).then(([m,h])=>{setModels(m.models);setHistory(h.items)}).catch(e=>setError(e.message)) },[]); return <><div className="model-grid">{models.map(m=><div className="model-chip" key={m}><FlaskConical size={16}/><b>{m.replaceAll('_',' ')}</b><small>Available · training not implied</small></div>)}</div><div className="surface table-surface"><div className="surface-heading"><div><div className="eyebrow">RECENT EVALUATIONS</div><h3>Training & validation history</h3></div><span className="count-badge">{history.length}</span></div>{error ? <p className="inline-error">{error}</p> : history.length ? <div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>MODEL</th><th>HORIZON</th><th>STATUS</th><th>CREATED</th></tr></thead><tbody>{history.map((r,i)=><tr key={String(r.id||i)}><td>{String(r.symbol)}</td><td>{String(r.model_name)}</td><td>{String(r.horizon)} days</td><td><span className={`status-label ${r.eligible ? 'online' : 'offline'}`}>{String(r.status)}</span></td><td>{r.created_at ? new Date(String(r.created_at)).toLocaleString() : '—'}</td></tr>)}</tbody></table></div> : <EmptyState title="No evaluation records" text="Run the model evaluation API after syncing enough historical observations."/>}</div></> }
function BacktestForm({ symbol, exchange }: {symbol:string;exchange:string}) { const [stock,setStock]=useState(symbol); const [market,setMarket]=useState(exchange); const [strategy,setStrategy]=useState('sma_crossover'); const [capital,setCapital]=useState('100000'); const [start,setStart]=useState('2024-01-01'); const [end,setEnd]=useState('2025-12-31'); const [result,setResult]=useState<Record<string,unknown>|null>(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false); useEffect(()=>{setStock(symbol);setMarket(exchange)},[symbol,exchange]); const submit=async()=>{setBusy(true);setError('');setResult(null);try{const r=await api<Record<string,unknown>>('/backtest',{method:'POST',body:JSON.stringify({symbol:stock,exchange:market,interval:'1d',start:`${start}T00:00:00Z`,end:`${end}T23:59:59Z`,strategy,initial_capital:Number(capital),transaction_cost_bps:10,slippage_bps:5,position_fraction:1,fast_window:20,slow_window:50})});setResult(r)}catch(e){setError(e instanceof Error?e.message:'Backtest failed')}finally{setBusy(false)}}; return <><div className="surface form-surface"><div className="form-grid"><label>SYMBOL<input value={stock} onChange={e=>setStock(e.target.value.toUpperCase())}/></label><label>EXCHANGE<select value={market} onChange={e=>setMarket(e.target.value)}><option>NSE</option><option>BSE</option><option>NYSE</option><option>NASDAQ</option></select></label><label>STRATEGY<select value={strategy} onChange={e=>setStrategy(e.target.value)}><option value="sma_crossover">SMA crossover (20 / 50)</option><option value="buy_and_hold">Buy & hold benchmark</option></select></label><label>INITIAL CAPITAL<input type="number" min="1" value={capital} onChange={e=>setCapital(e.target.value)}/></label><label>START DATE<input type="date" value={start} onChange={e=>setStart(e.target.value)}/></label><label>END DATE<input type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label></div><div className="form-note"><Clock3 size={15}/> Simulated orders execute at the next available bar open. Costs: 10 bps transaction + 5 bps slippage. Position fraction: 100%.</div><button className="button button-primary" onClick={submit} disabled={busy||!stock||Number(capital)<=0}>{busy?<><RefreshCw size={15} className="spin"/> Running simulation…</>:<><FlaskConical size={15}/> Run backtest</>}</button>{error&&<p className="inline-error">{error}</p>}</div>{result&&<ResultPanel title="Backtest results" data={result}/>}<div className="disclaimer"><ShieldCheck size={17}/> Backtest output depends on data quality and execution assumptions. It does not establish future profitability.</div></> }
function ComingSoon({title,description,icon:Icon}:{title:string;description:string;icon:typeof Wallet}) { return <section className="coming-soon"><div className="coming-icon"><Icon size={25}/></div><div className="eyebrow">PLANNED MODULE</div><h2>{title}</h2><p>{description}</p><span className="status-label">NOT YET IMPLEMENTED</span></section> }



type AssistantMessage = { role: 'user' | 'assistant'; content: string; created_at?: string }
type AssistantSource = { id: string; type: string; label: string; url?: string; publisher?: string; timestamp?: string; data_status?: string }
function AssistantPanel({stocks, selectedSymbol, exchange}:{stocks:Stock[];selectedSymbol:string;exchange:string}) {
  const [stock,setStock]=useState(selectedSymbol)
  const [market,setMarket]=useState(exchange)
  const [compare,setCompare]=useState('')
  const [mode,setMode]=useState<'beginner'|'analyst'>('beginner')
  const [message,setMessage]=useState('')
  const [messages,setMessages]=useState<AssistantMessage[]>([])
  const [sources,setSources]=useState<AssistantSource[]>([])
  const [conversationId,setConversationId]=useState<string|undefined>()
  const [provider,setProvider]=useState<Record<string,unknown>|null>(null)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>{setStock(selectedSymbol);setMarket(exchange)},[selectedSymbol,exchange])
  useEffect(()=>{
    api<Record<string,unknown>>('/assistant/status').then(setProvider).catch(e=>setError(e.message))
    const saved=localStorage.getItem('stockmind_assistant_conversation')
    if(saved){setConversationId(saved);api<{messages:AssistantMessage[]}>(`/assistant/conversations/${saved}`).then(r=>setMessages(r.messages)).catch(()=>{localStorage.removeItem('stockmind_assistant_conversation');setConversationId(undefined)})}
  },[])
  const send=async()=>{
    const prompt=message.trim(); if(!prompt||busy)return
    setBusy(true);setError('');setMessage('')
    const pending:AssistantMessage={role:'user',content:prompt,created_at:new Date().toISOString()}
    setMessages(prev=>[...prev,pending])
    try{
      const symbols=[stock,compare].filter(Boolean)
      const result=await api<{conversation_id:string;answer:string;provider:string;model:string;llm_enabled:boolean;sources:AssistantSource[];disclaimer:string}>('/assistant/chat',{method:'POST',body:JSON.stringify({message:prompt,symbols,exchange:market,mode,conversation_id:conversationId})})
      setConversationId(result.conversation_id);localStorage.setItem('stockmind_assistant_conversation',result.conversation_id)
      setMessages(prev=>[...prev,{role:'assistant',content:result.answer,created_at:new Date().toISOString()}]);setSources(result.sources||[])
      setProvider(prev=>({...prev,llm_enabled:result.llm_enabled,provider:result.provider,model:result.model,mode:result.llm_enabled?'llm_grounded':'offline_grounded'}))
    }catch(e){setMessages(prev=>prev.slice(0,-1));setMessage(prompt);setError(e instanceof Error?e.message:'Assistant request failed')}
    finally{setBusy(false)}
  }
  const newChat=()=>{setConversationId(undefined);localStorage.removeItem('stockmind_assistant_conversation');setMessages([]);setSources([]);setError('')}
  return <section className="page-surface assistant-page">
    <div className="assistant-heading"><div><div className="eyebrow">GROUNDED FINANCIAL RESEARCH</div><h2>AI market assistant</h2><p className="section-desc">Ask about indicators, stored forecasts, signals, historical tests and company news. Numerical claims are retrieved from StockMind records.</p></div><button className="button button-secondary" onClick={newChat}>New conversation</button></div>
    <div className="assistant-status surface"><div className="assistant-status-icon"><BrainCircuit size={19}/></div><div><b>{provider?.llm_enabled?'LLM connected · grounded mode':'Offline grounded mode'}</b><small>{provider?.llm_enabled?`${String(provider.provider)} · ${String(provider.model)}`:'No LLM configured. Stock facts and educational definitions still work; natural-language synthesis is disabled.'}</small></div><span className={`status-label ${provider?.llm_enabled?'online':''}`}>{provider?.llm_enabled?'AI ENABLED':'FACT MODE'}</span></div>
    <div className="assistant-controls surface"><label>PRIMARY STOCK<select value={stock} onChange={e=>setStock(e.target.value)}><option value="">No stock selected</option>{stocks.filter(s=>s.exchange===market).map(s=><option key={s.symbol} value={s.symbol}>{s.symbol} · {s.name||s.symbol}</option>)}</select></label><label>EXCHANGE<select value={market} onChange={e=>{setMarket(e.target.value);setStock('');setCompare('')}}><option>NSE</option><option>BSE</option><option>NYSE</option><option>NASDAQ</option></select></label><label>COMPARE WITH (OPTIONAL)<select value={compare} onChange={e=>setCompare(e.target.value)}><option value="">None</option>{stocks.filter(s=>s.exchange===market&&s.symbol!==stock).map(s=><option key={s.symbol} value={s.symbol}>{s.symbol}</option>)}</select></label><label>EXPLANATION MODE<select value={mode} onChange={e=>setMode(e.target.value as 'beginner'|'analyst')}><option value="beginner">Beginner friendly</option><option value="analyst">Analyst / technical</option></select></label></div>
    <div className="assistant-chat surface"><div className="assistant-chat-top"><div><b>Research conversation</b><small>Market facts are timestamped; model outputs are labelled separately.</small></div><span className="count-badge">{messages.length} messages</span></div>
      <div className="assistant-messages">{messages.length===0?<div className="assistant-welcome"><div className="coming-icon"><Sparkles size={24}/></div><b>What would you like to understand?</b><p>Try one of these questions:</p><div className="assistant-prompts"><button onClick={()=>setMessage('Explain the latest technical indicators and what they mean.')}>Explain the technical indicators</button><button onClick={()=>setMessage('Summarize the latest stored news and its sentiment.')}>Summarize company news</button><button onClick={()=>setMessage('Explain the latest model forecast and its uncertainty.')}>Explain the latest forecast</button><button onClick={()=>setMessage('Compare the available data for these two companies.')}>Compare two companies</button></div></div>:messages.map((item,i)=><article key={`${item.created_at}-${i}`} className={`chat-bubble ${item.role}`}><small>{item.role==='user'?'YOU':'STOCKMIND AI'}</small><p>{item.content}</p></article>)}{busy&&<div className="chat-bubble assistant"><small>STOCKMIND AI</small><p>Retrieving application data and preparing an answer…</p></div>}</div>
      {error&&<p className="inline-error">{error}</p>}
      <div className="assistant-composer"><textarea value={message} onChange={e=>setMessage(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}}} placeholder="Ask about a stock, indicator, forecast, news item or strategy…" rows={3}/><button className="button button-primary" onClick={send} disabled={busy||!message.trim()}>{busy?<RefreshCw size={15} className="spin"/>:<Sparkles size={15}/>} {busy?'Thinking…':'Ask StockMind'}</button></div>
    </div>
    {sources.length>0&&<div className="surface assistant-sources"><div className="surface-heading"><div><div className="eyebrow">RETRIEVAL TRACE</div><h3>Sources used for the latest answer</h3></div><span className="count-badge">{sources.length}</span></div><div className="source-list">{sources.map(src=><div className="source-row" key={src.id}><span className="source-id">{src.id}</span><div><b>{src.label}</b><small>{src.type.replaceAll('_',' ')}{src.publisher?` · ${src.publisher}`:''}{src.timestamp?` · ${new Date(src.timestamp).toLocaleString()}`:''}{src.data_status?` · ${src.data_status}`:''}</small></div>{src.url&&<a href={src.url} target="_blank" rel="noreferrer">Open source ↗</a>}</div>)}</div></div>}
    <div className="disclaimer"><ShieldCheck size={17}/> When an external LLM is enabled, your prompt and selected retrieved records are sent to that configured provider. Research and education only; forecasts are uncertain, headlines may be incomplete, and no trades are executed.</div>
  </section>
}

type NewsArticle = { id:number; symbol:string; company_name:string; title:string; url:string; source:string; published_at:string; timestamp_type:string; retrieved_at:string; provider:string; event_tags:string[]; sentiment?:{label:string;score:number;model:string}|null }
function NewsPanel({symbol, exchange, companyName}:{symbol:string;exchange:string;companyName:string}) {
  const [name,setName]=useState(companyName); const [items,setItems]=useState<NewsArticle[]>([]); const [summary,setSummary]=useState<Record<string,unknown>|null>(null); const [busy,setBusy]=useState(false); const [error,setError]=useState(''); const [notice,setNotice]=useState('')
  useEffect(()=>{setName(companyName)},[companyName])
  const load=async()=>{if(!symbol)return;try{const [news,stats]=await Promise.all([api<{items:NewsArticle[]}>(`/news?symbol=${encodeURIComponent(symbol)}&limit=50`),api<Record<string,unknown>>(`/news/sentiment/${encodeURIComponent(symbol)}`)]);setItems(news.items);setSummary(stats)}catch(e){setError(e instanceof Error?e.message:'Unable to load news')}}
  useEffect(()=>{load()},[symbol])
  const sync=async()=>{if(!symbol||!name.trim())return;setBusy(true);setError('');setNotice('');try{const q=new URLSearchParams({symbol,company_name:name,limit:'25'});const r=await api<{fetched:number;inserted:number;duplicates_skipped:number;provider:string}>(`/news/sync?${q.toString()}`,{method:'POST'});setNotice(`${r.inserted} new headlines stored; ${r.duplicates_skipped} duplicates skipped (${r.provider}).`);await load()}catch(e){setError(e instanceof Error?e.message:'News synchronization failed')}finally{setBusy(false)}}
  const counts=(summary?.sentiment_counts||{}) as Record<string,number>
  return <section className="page-surface"><div className="eyebrow">NEWS INTELLIGENCE · {exchange}</div><h2>News & sentiment</h2><p className="section-desc">Company-related headlines discovered through GDELT. Headlines are attributed to their publisher and sentiment is an analytical aid, not a trading signal.</p><div className="surface form-surface"><div className="form-grid"><label>SELECTED SYMBOL<input value={symbol} readOnly/></label><label>COMPANY NAME<input value={name} onChange={e=>setName(e.target.value)}/></label><label>NEWS PROVIDER<input value="GDELT public news index" readOnly/></label></div><div className="form-note"><Newspaper size={15}/> Search results may be incomplete or loosely associated with the company. GDELT timestamps represent first-seen time, not verified publisher publication time.</div><button className="button button-primary" onClick={sync} disabled={busy||!symbol||!name.trim()}>{busy?<><RefreshCw size={15} className="spin"/> Discovering headlines…</>:<><RefreshCw size={15}/> Fetch company news</>}</button>{error&&<p className="inline-error">{error}</p>}{notice&&<p className="success-text">{notice}</p>}</div><div className="metric-grid news-metrics"><Metric label="ARTICLES" value={String(summary?.article_count??0)} detail="Stored unique headlines" icon={Newspaper}/><Metric label="POSITIVE" value={String(counts.positive??0)} detail="Headline classification" icon={Activity} tone="positive"/><Metric label="NEGATIVE" value={String(counts.negative??0)} detail="Headline classification" icon={Activity} tone="negative"/><Metric label="AVG SENTIMENT" value={summary?.average_sentiment==null?'—':Number(summary.average_sentiment).toFixed(2)} detail="Lexical score, −1 to +1" icon={Gauge}/></div><div className="surface news-list-surface"><div className="surface-heading"><div><div className="eyebrow">SOURCE-ATTRIBUTED HEADLINES</div><h3>{symbol||'Selected company'} news</h3></div><span className="count-badge">{items.length}</span></div>{items.length?<div className="news-list">{items.map(item=><article className="news-item" key={item.id}><div className="news-meta"><span>{item.source}</span><span>{item.timestamp_type==='source_first_seen'?'First seen':'Published'} · {new Date(item.published_at).toLocaleString()}</span><span className={`sentiment-pill ${item.sentiment?.label||'neutral'}`}>{item.sentiment?.label||'unscored'}</span></div><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a><small>{item.provider} · {item.sentiment?.model||'No sentiment model'}{item.event_tags?.length?` · Events: ${item.event_tags.join(', ')}`:''}</small></article>)}</div>:<EmptyState title="No news stored for this symbol" text="Enter or confirm the company name and fetch news. No headlines are fabricated when the provider has no results."/>}</div><div className="disclaimer"><ShieldCheck size={17}/> Sentiment currently uses a transparent financial lexicon by default. Optional local FinBERT support is available when its model weights are installed. Headline-only sentiment can miss context, sarcasm, negation and article details.</div></section>
}


type Instrument = { id:number; symbol:string; name:string|null; exchange:string; currency:string; isin:string|null; sector:string|null; industry:string|null; listing_status:string; market_data_available:boolean }
function InstrumentExplorer({onAnalyze}:{onAnalyze:(symbol:string,exchange:string)=>void}) {
  const [query,setQuery]=useState(''); const [exchange,setExchange]=useState(''); const [sector,setSector]=useState('');
  const [items,setItems]=useState<Instrument[]>([]); const [sectors,setSectors]=useState<string[]>([]); const [total,setTotal]=useState(0);
  const [page,setPage]=useState(1); const [loading,setLoading]=useState(false); const [error,setError]=useState(''); const [importing,setImporting]=useState(false); const [message,setMessage]=useState('');
  useEffect(()=>{ api<string[]>('/instruments/sectors').then(setSectors).catch(()=>setSectors([])) },[])
  useEffect(()=>{ const timer=window.setTimeout(()=>{setLoading(true);setError(''); const params=new URLSearchParams({q:query, page:String(page),page_size:'50'}); if(exchange)params.set('exchange',exchange);if(sector)params.set('sector',sector); api<{items:Instrument[];total:number}>(`/instruments?${params}`).then(r=>{setItems(r.items);setTotal(r.total)}).catch(e=>setError(e instanceof Error?e.message:'Search failed')).finally(()=>setLoading(false))},250); return ()=>window.clearTimeout(timer) },[query,exchange,sector,page]);
  const importCsv=async(file:File)=>{setImporting(true);setError('');setMessage('');try{const form=new FormData();form.append('file',file);const token=localStorage.getItem('stockmind_access_token');const res=await fetch(`${API}/instruments/import-csv`,{method:'POST',headers:token?{Authorization:`Bearer ${token}`}:{},body:form});const body=await res.json();if(!res.ok)throw new Error(body.detail||'Import failed');setMessage(`${body.created} added · ${body.updated} updated · ${body.skipped} skipped`);setPage(1);setQuery('')}catch(e){setError(e instanceof Error?e.message:'Import failed')}finally{setImporting(false)}};
  return <section className="page-surface instrument-explorer"><div className="eyebrow">NSE · BSE INSTRUMENT MASTER</div><h2>Explore stocks</h2><p className="section-desc">Search by company name, trading symbol or ISIN. Discovery is separate from price-data availability.</p>
    <div className="instrument-search"><Search size={19}/><input autoComplete="off" value={query} onChange={e=>{setQuery(e.target.value);setPage(1)}} placeholder="Search companies or symbols — e.g. Tata, Infosys, HDFCBANK"/><span>{total.toLocaleString('en-IN')} instruments</span></div>
    <div className="explorer-controls"><select value={exchange} onChange={e=>{setExchange(e.target.value);setPage(1)}}><option value="">All exchanges</option><option value="NSE">NSE</option><option value="BSE">BSE</option></select><select value={sector} onChange={e=>{setSector(e.target.value);setPage(1)}}><option value="">All sectors</option>{sectors.map(x=><option key={x}>{x}</option>)}</select><label className="button button-secondary import-button">{importing?'Importing…':'Import exchange CSV'}<input type="file" accept=".csv,text/csv" disabled={importing} onChange={e=>{const f=e.target.files?.[0];if(f)void importCsv(f);e.currentTarget.value=''}}/></label></div>
    {message&&<div className="alert alert-success">{message}</div>}{error&&<div className="alert alert-error">{error}</div>}
    <div className="table-wrap"><table><thead><tr><th>COMPANY</th><th>SYMBOL</th><th>EXCHANGE</th><th>SECTOR</th><th>PRICE DATA</th><th></th></tr></thead><tbody>{items.map(x=><tr key={x.id}><td><b>{x.name||x.symbol}</b><small>{x.isin||'ISIN unavailable'}</small></td><td>{x.symbol}</td><td><span className="exchange-badge">{x.exchange}</span></td><td>{x.sector||'—'}</td><td><span className={`status-label ${x.market_data_available?'online':''}`}>{x.market_data_available?'Available':'Not synced'}</span></td><td><button className="table-action" onClick={()=>onAnalyze(x.symbol,x.exchange)}>Analyze</button></td></tr>)}</tbody></table>{!loading&&!items.length&&<div className="empty-state"><b>{query?'No matching companies':'Instrument directory is empty'}</b><p>{query?'Try a company name, ticker or ISIN.':'Import an official NSE/BSE instrument-master CSV to populate the directory. The app will not invent or guess listed securities.'}</p></div>}{loading&&<div className="empty-state">Searching instrument master…</div>}</div>
    <div className="pagination-row"><span>Page {page} · {total.toLocaleString('en-IN')} results</span><div><button className="button button-secondary" disabled={page<=1} onClick={()=>setPage(p=>p-1)}>Previous</button><button className="button button-secondary" disabled={page*50>=total} onClick={()=>setPage(p=>p+1)}>Next</button></div></div>
    <p className="method-note">The directory is populated from exchange instrument-master CSV files. A listed instrument can be discovered even when historical market data has not yet been fetched.</p>
  </section>
}
