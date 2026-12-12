from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StockPrediction(Base):
    __tablename__ = "stock_predictions"
    __table_args__ = (
        Index("ix_prediction_stock_horizon_created", "stock_id", "horizon", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"))
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    exchange: Mapped[str] = mapped_column(String(16))
    interval: Mapped[str] = mapped_column(String(12))
    horizon: Mapped[int] = mapped_column(Integer)
    model_name: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(180))
    reference_price: Mapped[float] = mapped_column(Float)
    predicted_return: Mapped[float] = mapped_column(Float)
    predicted_price: Mapped[float] = mapped_column(Float)
    direction: Mapped[str] = mapped_column(String(16))
    lower_price_90: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_price_90: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_return_std: Mapped[float | None] = mapped_column(Float, nullable=True)
    calibration_observations: Mapped[int] = mapped_column(Integer, default=0)
    source_data_status: Mapped[str] = mapped_column(String(16))
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    diagnostics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
