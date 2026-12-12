from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class OHLCVBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass(frozen=True)
class MarketDataResult:
    symbol: str
    provider_symbol: str
    exchange: str
    currency: str
    interval: str
    bars: list[OHLCVBar]
    retrieved_at: datetime
    data_status: Literal["historical", "delayed", "real_time"]
    provider: str


class MarketDataProvider(ABC):
    """Provider contract. Implementations must not overstate data freshness."""

    @abstractmethod
    def fetch_history(
        self, symbol: str, exchange: str, period: str = "1y", interval: str = "1d"
    ) -> MarketDataResult:
        raise NotImplementedError
