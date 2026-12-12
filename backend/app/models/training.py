from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ModelTrainingHistory(Base):
    __tablename__ = "model_training_history"
    __table_args__ = (Index("ix_training_symbol_horizon_created", "symbol", "horizon", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int | None] = mapped_column(ForeignKey("stocks.id", ondelete="SET NULL"), nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    exchange: Mapped[str] = mapped_column(String(16))
    model_name: Mapped[str] = mapped_column(String(64), index=True)
    horizon: Mapped[int] = mapped_column(Integer)
    interval: Mapped[str] = mapped_column(String(12), default="1d")
    dataset_rows: Mapped[int] = mapped_column(Integer)
    training_seconds: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), default="evaluated")
    eligible: Mapped[bool] = mapped_column(default=False)
    metrics: Mapped[dict] = mapped_column(JSON)
    rejection_reasons: Mapped[list] = mapped_column(JSON, default=list)
    artifact_version: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
