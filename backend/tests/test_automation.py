from app.automation.runner import _watchlist


def test_watchlist_parses_exchange_pairs(monkeypatch):
    monkeypatch.setenv("STOCKMIND_WATCHLIST", "reliance:nse,TCS:NSE, AAPL:NASDAQ,ignored:UNKNOWN")
    assert _watchlist() == [
        ("RELIANCE", "NSE"),
        ("TCS", "NSE"),
        ("AAPL", "NASDAQ"),
    ]


def test_watchlist_uses_safe_default_when_unset(monkeypatch):
    monkeypatch.delenv("STOCKMIND_WATCHLIST", raising=False)
    assert _watchlist() == [
        ("RELIANCE", "NSE"),
        ("TCS", "NSE"),
        ("INFY", "NSE"),
        ("HDFCBANK", "NSE"),
        ("ITC", "NSE"),
    ]
