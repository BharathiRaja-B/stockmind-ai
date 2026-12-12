from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TradingSignal(Base):
    __tablename__ = "trading_signals"
    __table_args__ = (Index("ix_signal_stock_horizon_created", "stock_id", "horizon", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    exchange: Mapped[str] = mapped_column(String(16))
    interval: Mapped[str] = mapped_column(String(12))
    horizon: Mapped[int] = mapped_column(Integer)
    classification: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)
    reference_price: Mapped[float] = mapped_column(Float)
    entry_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_1: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_2: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_reward: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[dict] = mapped_column(JSON, default=dict)
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("stock_predictions.id"), nullable=True)
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
