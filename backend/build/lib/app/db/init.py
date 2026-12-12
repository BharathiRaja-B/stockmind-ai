from app.db.base import Base
from app.db.session import get_engine
from app.models import (  # noqa: F401 — register metadata
    BacktestResult, MarketBar, ModelTrainingHistory, NewsArticle, SentimentScore,
    Stock, StockPrediction, TradingSignal, AssistantConversation, AssistantMessage,
    Portfolio, PortfolioTransaction, WatchlistItem,
)


def create_tables() -> None:
    """Create missing tables for local development and the initial MVP deployment."""
    Base.metadata.create_all(bind=get_engine())
