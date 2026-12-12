import { useEffect, useMemo, useState } from 'react'
import { Activity, Plus, RefreshCw, ShieldCheck, Trash2, Wallet } from 'lucide-react'

const API = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api').replace(/\/$/, '')
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...(localStorage.getItem('stockmind_access_token') ? { Authorization: `Bearer ${localStorage.getItem('stockmind_access_token')}` } : {}), ...(init?.headers || {}) } })
  const body = await response.json().catch(() => ({}))
  if (response.status === 401 && localStorage.getItem('stockmind_access_token')) { localStorage.removeItem('stockmind_access_token'); localStorage.removeItem('stockmind_assistant_conversation'); window.location.reload() }
  if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`)
  return body as T
}
type Instrument = { symbol: string; name?: string | null; exchange: string; currency: string }
type Holding = { symbol: string; name?: string; exchange: string; currency: string; quantity: number; average_cost: number; cost_basis: number; current_price: number | null; current_price_at: string | null; current_value: number | null; unrealized_pnl: number | null; realized_pnl: number; return_pct: number | null; allocation_pct: number | null; data_status: string | null; included_in_base_currency_totals: boolean }
type PortfolioData = { portfolio: { id: number; name: string; base_currency: string }; summary: { total_invested: number; current_market_value: number; unrealized_pnl: number; realized_pnl: number; total_pnl: number; total_return_pct: number | null; priced_holdings: number; unpriced_holdings: number; excluded_currencies: string[] }; holdings: Holding[]; methodology: string }
type Risk = { available: boolean; reason?: string; observations?: number; annualized_volatility_pct?: number; annualized_sharpe_ratio?: number | null; annualized_sortino_ratio?: number | null; historical_max_drawdown_pct?: number; correlation_matrix?: Record<string, Record<string, number>>; methodology?: string }
type WatchItem = { id: number; symbol: string; name?: string; exchange: string; currency: string; latest_close: number | null; price_timestamp: string | null; data_status: string | null; latest_prediction?: { direction: string; predicted_return_pct: number; horizon: number; created_at: string } | null; latest_signal?: { classification: string; created_at: string } | null; notes?: string }
const fmt = (value: number | null | undefined, currency = 'INR') => value == null ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency, maximumFractionDigits: 2 }).format(value)
const pct = (value: number | null | undefined) => value == null ? '—' : `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`

export default function PortfolioPanel({ stocks }: { stocks: Instrument[] }) {
  const [portfolios, setPortfolios] = useState<PortfolioData[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [detail, setDetail] = useState<PortfolioData | null>(null)
  const [risk, setRisk] = useState<Risk | null>(null)
  const [watchlist, setWatchlist] = useState<WatchItem[]>([])
  const [transactions, setTransactions] = useState<Record<string, unknown>[]>([])
  const [portfolioName, setPortfolioName] = useState('My portfolio')
  const [currency, setCurrency] = useState('INR')
  const [symbol, setSymbol] = useState('')
  const [exchange, setExchange] = useState('NSE')
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY')
  const [quantity, setQuantity] = useState('1')
  const [price, setPrice] = useState('')
  const [fees, setFees] = useState('0')
  const [executedAt, setExecutedAt] = useState(new Date().toISOString().slice(0, 16))
  const [watchSymbol, setWatchSymbol] = useState('')
  const [watchExchange, setWatchExchange] = useState('NSE')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const selectedStock = useMemo(() => stocks.find(s => s.symbol === symbol && s.exchange === exchange), [stocks, symbol, exchange])
  const loadPortfolioList = async (preferred?: number) => {
    const rows = await request<PortfolioData[]>('/portfolio')
    setPortfolios(rows)
    const id = preferred ?? selectedId ?? rows[0]?.portfolio.id ?? null
    setSelectedId(id)
    if (id) await loadPortfolio(id)
    else { setDetail(null); setRisk(null); setWatchlist([]); setTransactions([]) }
  }
  const loadPortfolio = async (id: number) => {
    const [p, r, w, t] = await Promise.all([
      request<PortfolioData>(`/portfolio/${id}`),
      request<Risk>(`/portfolio/${id}/risk`),
      request<WatchItem[]>(`/portfolio/${id}/watchlist`),
      request<Record<string, unknown>[]>(`/portfolio/${id}/transactions?limit=50`),
    ])
    setDetail(p); setRisk(r); setWatchlist(w); setTransactions(t)
  }
  useEffect(() => { loadPortfolioList().catch(e => setError(e.message)) }, [])
  useEffect(() => { if (selectedStock) setCurrency(selectedStock.currency || 'INR') }, [selectedStock])
  const run = async (fn: () => Promise<void>, success?: string) => {
    setBusy(true); setError(''); setNotice('')
    try { await fn(); if (success) setNotice(success) } catch (e) { setError(e instanceof Error ? e.message : 'Portfolio operation failed') } finally { setBusy(false) }
  }
  const createPortfolio = () => run(async () => {
    const created = await request<PortfolioData>('/portfolio', { method: 'POST', body: JSON.stringify({ name: portfolioName, base_currency: currency }) })
    await loadPortfolioList(created.portfolio.id)
  }, 'Portfolio created.')
  const addTransaction = () => {
    if (!selectedId || !symbol || !Number(quantity) || !Number(price)) return
    return run(async () => {
      await request(`/portfolio/${selectedId}/transactions`, { method: 'POST', body: JSON.stringify({ symbol, exchange, side, quantity: Number(quantity), price: Number(price), fees: Number(fees || 0), executed_at: new Date(executedAt).toISOString() }) })
      await loadPortfolioList(selectedId)
    }, `${side} transaction recorded.`)
  }
  const addWatch = () => {
    if (!selectedId || !watchSymbol) return
    return run(async () => {
      await request(`/portfolio/${selectedId}/watchlist`, { method: 'POST', body: JSON.stringify({ symbol: watchSymbol, exchange: watchExchange }) })
      await loadPortfolio(selectedId)
    }, 'Instrument added to watchlist.')
  }
  const removeWatch = (id: number) => run(async () => {
    await request(`/portfolio/${selectedId}/watchlist/${id}`, { method: 'DELETE' })
    await loadPortfolio(selectedId!)
  }, 'Watchlist item removed.')

  return <section className="page-surface portfolio-page">
    <div className="page-title-row"><div><div className="eyebrow">HOLDINGS · PERFORMANCE · RISK</div><h2>Portfolio management</h2><p className="section-desc">Record investments manually and value them using the latest stored daily market close. No broker connection or order execution.</p></div><button className="button button-secondary" onClick={() => selectedId ? run(() => loadPortfolioList(selectedId)) : run(() => loadPortfolioList())} disabled={busy}><RefreshCw size={15} className={busy ? 'spin' : ''}/> Refresh</button></div>
    {!portfolios.length && <div className="surface form-surface portfolio-create"><h3>Create your first portfolio</h3><div className="form-grid"><label>PORTFOLIO NAME<input value={portfolioName} onChange={e => setPortfolioName(e.target.value)} maxLength={120}/></label><label>BASE CURRENCY<select value={currency} onChange={e => setCurrency(e.target.value)}><option>INR</option><option>USD</option><option>GBP</option><option>EUR</option></select></label></div><button className="button button-primary" onClick={createPortfolio} disabled={busy || !portfolioName.trim()}><Plus size={15}/> Create portfolio</button></div>}
    {portfolios.length > 0 && <>
      <div className="portfolio-toolbar surface"><label>ACTIVE PORTFOLIO<select value={selectedId ?? ''} onChange={e => { const id = Number(e.target.value); setSelectedId(id); run(() => loadPortfolio(id)) }}>{portfolios.map(p => <option key={p.portfolio.id} value={p.portfolio.id}>{p.portfolio.name} · {p.portfolio.base_currency}</option>)}</select></label><div className="portfolio-create-inline"><input aria-label="New portfolio name" value={portfolioName} onChange={e => setPortfolioName(e.target.value)} placeholder="New portfolio name"/><button className="button button-secondary" onClick={createPortfolio} disabled={busy || !portfolioName.trim()}><Plus size={14}/> New</button></div></div>
      {detail && <>
        <div className="metric-grid portfolio-metrics">
          <div className="metric-card"><div className="metric-top"><span>MARKET VALUE</span><Wallet size={17}/></div><strong>{fmt(detail.summary.current_market_value, detail.portfolio.base_currency)}</strong><small>{detail.summary.priced_holdings} holdings priced from stored closes</small></div>
          <div className="metric-card"><div className="metric-top"><span>INVESTED COST</span><Activity size={17}/></div><strong>{fmt(detail.summary.total_invested, detail.portfolio.base_currency)}</strong><small>Weighted-average cost, buy fees included</small></div>
          <div className="metric-card"><div className="metric-top"><span>UNREALIZED P&amp;L</span><Activity size={17}/></div><strong className={detail.summary.unrealized_pnl >= 0 ? 'positive' : 'negative'}>{fmt(detail.summary.unrealized_pnl, detail.portfolio.base_currency)}</strong><small>{pct(detail.summary.total_return_pct)} total return incl. realized P&amp;L</small></div>
          <div className="metric-card"><div className="metric-top"><span>REALIZED P&amp;L</span><Activity size={17}/></div><strong className={detail.summary.realized_pnl >= 0 ? 'positive' : 'negative'}>{fmt(detail.summary.realized_pnl, detail.portfolio.base_currency)}</strong><small>{detail.summary.unpriced_holdings} holdings without a stored price</small></div>
        </div>
        <div className="portfolio-columns">
          <div className="surface portfolio-holdings"><div className="surface-heading"><div><div className="eyebrow">CURRENT POSITIONS</div><h3>{detail.portfolio.name}</h3></div><span className="count-badge">{detail.holdings.length} holdings</span></div>
            {detail.holdings.length ? <div className="table-wrap"><table><thead><tr><th>INSTRUMENT</th><th>QTY</th><th>AVG COST</th><th>LAST STORED CLOSE</th><th>MARKET VALUE</th><th>UNREALIZED P&amp;L</th><th>ALLOCATION</th></tr></thead><tbody>{detail.holdings.map(h => <tr key={`${h.exchange}-${h.symbol}`}><td><b>{h.symbol}</b><small className="table-sub">{h.exchange} · {h.currency}</small></td><td>{h.quantity}</td><td>{fmt(h.average_cost,h.currency)}</td><td>{fmt(h.current_price,h.currency)}<small className="table-sub">{h.current_price_at ? new Date(h.current_price_at).toLocaleDateString() : 'No stored quote'}</small></td><td>{fmt(h.current_value,h.currency)}</td><td className={h.unrealized_pnl == null ? '' : h.unrealized_pnl >= 0 ? 'positive' : 'negative'}>{fmt(h.unrealized_pnl,h.currency)}</td><td>{h.allocation_pct == null ? '—' : `${h.allocation_pct.toFixed(1)}%`}</td></tr>)}</tbody></table></div> : <p className="empty-small">No transactions recorded. Add a BUY transaction to create a position.</p>}
            {(detail.summary.unpriced_holdings > 0 || detail.summary.excluded_currencies.length > 0) && <div className="form-note"><ShieldCheck size={15}/> {detail.summary.unpriced_holdings} holding(s) have no stored daily close. {detail.summary.excluded_currencies.length ? `Currency totals exclude ${detail.summary.excluded_currencies.join(', ')} because FX conversion is not configured.` : ''}</div>}
          </div>
          <div className="surface portfolio-risk"><div className="surface-heading"><div><div className="eyebrow">HISTORICAL RISK</div><h3>Risk snapshot</h3></div><span className="status-label">DAILY DATA</span></div>
            {risk?.available ? <div className="risk-grid"><div><small>ANNUALIZED VOLATILITY</small><b>{risk.annualized_volatility_pct?.toFixed(2)}%</b></div><div><small>SHARPE RATIO</small><b>{risk.annualized_sharpe_ratio?.toFixed(2) ?? '—'}</b></div><div><small>SORTINO RATIO</small><b>{risk.annualized_sortino_ratio?.toFixed(2) ?? '—'}</b></div><div><small>MAX DRAWDOWN</small><b>{risk.historical_max_drawdown_pct?.toFixed(2)}%</b></div><p>{risk.observations} aligned daily observations.</p></div> : <p className="empty-small">{risk?.reason || 'Risk statistics are not yet available.'}</p>}
            {risk?.methodology && <small className="method-note">{risk.methodology}</small>}
          </div>
        </div>
        <div className="portfolio-columns portfolio-forms">
          <div className="surface form-surface"><div className="eyebrow">TRANSACTION LEDGER</div><h3>Record a transaction</h3><div className="form-grid"><label>INSTRUMENT<select value={`${symbol}|${exchange}`} onChange={e => { const [s,x] = e.target.value.split('|'); setSymbol(s); setExchange(x) }}><option value="|">Select stored instrument</option>{stocks.map(s => <option key={`${s.exchange}-${s.symbol}`} value={`${s.symbol}|${s.exchange}`}>{s.symbol} · {s.exchange}</option>)}</select></label><label>SIDE<select value={side} onChange={e => setSide(e.target.value as 'BUY'|'SELL')}><option>BUY</option><option>SELL</option></select></label><label>QUANTITY<input type="number" min="0.00000001" step="any" value={quantity} onChange={e => setQuantity(e.target.value)}/></label><label>EXECUTION PRICE<input type="number" min="0.00000001" step="any" value={price} onChange={e => setPrice(e.target.value)}/></label><label>FEES / CHARGES<input type="number" min="0" step="any" value={fees} onChange={e => setFees(e.target.value)}/></label><label>EXECUTED AT<input type="datetime-local" value={executedAt} onChange={e => setExecutedAt(e.target.value)}/></label></div><button className="button button-primary" onClick={addTransaction} disabled={busy||!selectedId||!symbol||!Number(quantity)||!Number(price)}><Plus size={15}/> Save transaction</button></div>
          <div className="surface form-surface"><div className="eyebrow">WATCHLIST</div><h3>Monitor instruments</h3><div className="form-grid"><label>INSTRUMENT<select value={`${watchSymbol}|${watchExchange}`} onChange={e => { const [s,x] = e.target.value.split('|'); setWatchSymbol(s); setWatchExchange(x) }}><option value="|">Select instrument</option>{stocks.map(s => <option key={`${s.exchange}-${s.symbol}`} value={`${s.symbol}|${s.exchange}`}>{s.symbol} · {s.exchange}</option>)}</select></label></div><button className="button button-secondary" onClick={addWatch} disabled={busy||!watchSymbol}><Plus size={15}/> Add to watchlist</button>
            {watchlist.map(w => <div className="watchlist-row" key={w.id}><div><b>{w.symbol}</b><small>{w.exchange} · {w.data_status || 'No stored price'}{w.latest_prediction ? ` · ${w.latest_prediction.direction} ${w.latest_prediction.predicted_return_pct.toFixed(2)}% / ${w.latest_prediction.horizon}d` : ''}{w.latest_signal ? ` · Signal ${w.latest_signal.classification}` : ''}</small></div><strong>{fmt(w.latest_close,w.currency)}</strong><button className="icon-button" title="Remove from watchlist" onClick={() => removeWatch(w.id)}><Trash2 size={14}/></button></div>)}
          </div>
        </div>
        <div className="surface table-surface"><div className="surface-heading"><div><div className="eyebrow">AUDIT TRAIL</div><h3>Recent transactions</h3></div><span className="count-badge">{transactions.length}</span></div><div className="table-wrap"><table><thead><tr><th>DATE</th><th>INSTRUMENT</th><th>SIDE</th><th>QUANTITY</th><th>PRICE</th><th>FEES</th></tr></thead><tbody>{transactions.map((t,i)=><tr key={String(t.id||i)}><td>{new Date(String(t.executed_at)).toLocaleString()}</td><td><b>{String(t.symbol)}</b> · {String(t.exchange)}</td><td><span className={`status-label ${t.side==='BUY'?'online':'offline'}`}>{String(t.side)}</span></td><td>{String(t.quantity)}</td><td>{fmt(Number(t.price),String(t.currency||detail.portfolio.base_currency))}</td><td>{fmt(Number(t.fees),String(t.currency||detail.portfolio.base_currency))}</td></tr>)}</tbody></table></div></div>
      </>}
    </>}
    {error && <p className="inline-error">{error}</p>}{notice && <p className="success-text">{notice}</p>}
    <div className="disclaimer"><ShieldCheck size={16}/> Local personal-workspace ledger. Values use the latest stored daily close, not a live quote. Foreign-currency holdings are shown individually but excluded from base-currency totals until an FX source is configured. This version is not authenticated and must not be exposed as a multi-user public service.</div>
  </section>
}
