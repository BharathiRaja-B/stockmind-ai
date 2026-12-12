from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Stock(Base):
    __tablename__ = "stocks"
    __table_args__ = (UniqueConstraint("symbol", "exchange", name="uq_stock_symbol_exchange"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    exchange: Mapped[str] = mapped_column(String(16), index=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    isin: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    industry: Mapped[str | None] = mapped_column(String(160), nullable=True)
    security_type: Mapped[str] = mapped_column(String(32), default="EQUITY")
    listing_status: Mapped[str] = mapped_column(String(24), default="UNKNOWN", index=True)
    data_provider: Mapped[str] = mapped_column(String(32), default="yahoo_finance")
    bars: Mapped[list["MarketBar"]] = relationship(back_populates="stock", cascade="all, delete-orphan")


class MarketBar(Base):
    __tablename__ = "market_bars"
    __table_args__ = (
        UniqueConstraint("stock_id", "interval", "timestamp", name="uq_market_bar_stock_interval_time"),
        Index("ix_market_bars_stock_interval_timestamp", "stock_id", "interval", "timestamp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("stocks.id", ondelete="CASCADE"))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    interval: Mapped[str] = mapped_column(String(12), default="1d")
    open: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    high: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    low: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    close: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    volume: Mapped[int] = mapped_column()
    provider: Mapped[str] = mapped_column(String(32), default="yahoo_finance")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data_status: Mapped[str] = mapped_column(String(16), default="historical")

    stock: Mapped[Stock] = relationship(back_populates="bars")
