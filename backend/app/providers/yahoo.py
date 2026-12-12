from datetime import datetime, timezone

import pandas as pd
from app.providers.base import MarketDataProvider, MarketDataResult, OHLCVBar

EXCHANGE_SUFFIXES = {"NSE": ".NS", "BSE": ".BO"}


class YahooFinanceProvider(MarketDataProvider):
    """Yahoo Finance adapter intended for research/prototyping, not exchange-grade feeds."""

    provider_name = "yahoo_finance"

    @staticmethod
    def to_provider_symbol(symbol: str, exchange: str) -> str:
        clean = symbol.strip().upper()
        suffix = EXCHANGE_SUFFIXES.get(exchange.upper())
        if suffix and not clean.endswith(suffix):
            return f"{clean}{suffix}"
        return clean

    def fetch_history(
        self, symbol: str, exchange: str, period: str = "1y", interval: str = "1d"
    ) -> MarketDataResult:
        try:
            import yfinance as yf
        except ImportError as exc:
            raise RuntimeError("yfinance is not installed. Install backend dependencies first.") from exc

        provider_symbol = self.to_provider_symbol(symbol, exchange)
        ticker = yf.Ticker(provider_symbol)
        frame = ticker.history(period=period, interval=interval, auto_adjust=False, actions=False)
        if frame.empty:
            raise ValueError(f"No historical market data returned for {provider_symbol}")

        frame = frame.rename(columns=str.lower)
        bars: list[OHLCVBar] = []
        for timestamp, row in frame.iterrows():
            stamp = timestamp.to_pydatetime()
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            bars.append(
                OHLCVBar(
                    timestamp=stamp,
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=int(row["volume"]),
                )
            )

        currency = "INR" if exchange.upper() in {"NSE", "BSE"} else "USD"
        return MarketDataResult(
            symbol=symbol.strip().upper(),
            provider_symbol=provider_symbol,
            exchange=exchange.upper(),
            currency=currency,
            interval=interval,
            bars=bars,
            retrieved_at=datetime.now(timezone.utc),
            data_status="historical",
            provider=self.provider_name,
        )
