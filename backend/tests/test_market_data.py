from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.market import MarketBar, Stock
from app.providers.base import MarketDataResult, OHLCVBar
from app.providers.yahoo import YahooFinanceProvider
from app.services.market_data import sync_history, validate_result


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def make_result(bars):
    return MarketDataResult(
        symbol="RELIANCE", provider_symbol="RELIANCE.NS", exchange="NSE", currency="INR",
        interval="1d", bars=bars, retrieved_at=datetime.now(timezone.utc),
        data_status="historical", provider="test_provider",
    )


def test_yahoo_symbol_mapping():
    provider = YahooFinanceProvider()
    assert provider.to_provider_symbol("reliance", "NSE") == "RELIANCE.NS"
    assert provider.to_provider_symbol("TCS", "BSE") == "TCS.BO"
    assert provider.to_provider_symbol("AAPL", "NASDAQ") == "AAPL"


def test_validation_deduplicates_and_drops_invalid_rows():
    stamp = datetime(2025, 1, 2, tzinfo=timezone.utc)
    good = OHLCVBar(stamp, 100, 110, 95, 105, 1000)
    duplicate = OHLCVBar(stamp, 101, 111, 96, 106, 1200)
    invalid = OHLCVBar(datetime(2025, 1, 3, tzinfo=timezone.utc), 100, 90, 95, 105, 100)
    cleaned = validate_result(make_result([good, duplicate, invalid]))
    assert len(cleaned.bars) == 1
    assert cleaned.bars[0].close == 106


def test_sync_persists_skips_unchanged_and_updates_revised_bars(db_session):
    first_bars = [
        OHLCVBar(datetime(2025, 1, day, tzinfo=timezone.utc), 100, 110, 95, 105, 1000)
        for day in (2, 3)
    ]
    revised_bars = [
        OHLCVBar(datetime(2025, 1, 2, tzinfo=timezone.utc), 100, 112, 95, 108, 1200),
        first_bars[1],
    ]

    class StubProvider:
        bars = first_bars
        def fetch_history(self, symbol, exchange, period="1y", interval="1d"):
            return make_result(self.bars)

    provider = StubProvider()
    first = sync_history(db_session, provider, "RELIANCE", "NSE")
    provider.bars = revised_bars
    second = sync_history(db_session, provider, "RELIANCE", "NSE")
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert second["updated_existing"] == 1
    assert second["skipped_existing"] == 1
    revised = db_session.query(MarketBar).filter(MarketBar.timestamp == datetime(2025, 1, 2, tzinfo=timezone.utc)).one()
    assert float(revised.close) == 108
    assert revised.volume == 1200
    assert db_session.query(Stock).count() == 1
    assert db_session.query(MarketBar).count() == 2
