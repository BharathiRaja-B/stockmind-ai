from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class NewsArticle(Base):
    __tablename__ = "news_articles"
    __table_args__ = (
        UniqueConstraint("symbol", "canonical_url", name="uq_news_symbol_canonical_url"),
        UniqueConstraint("symbol", "title_hash", name="uq_news_symbol_title_hash"),
        Index("ix_news_symbol_published", "symbol", "published_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    company_name: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(1000))
    url: Mapped[str] = mapped_column(Text)
    canonical_url: Mapped[str] = mapped_column(Text)
    title_hash: Mapped[str] = mapped_column(String(64))
    source_name: Mapped[str] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(32), nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timestamp_type: Mapped[str] = mapped_column(String(32), default="publisher_published")
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    provider: Mapped[str] = mapped_column(String(32), default="gdelt")
    event_tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    sentiment: Mapped["SentimentScore | None"] = relationship(
        back_populates="article", cascade="all, delete-orphan", uselist=False
    )


class SentimentScore(Base):
    __tablename__ = "sentiment_scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("news_articles.id", ondelete="CASCADE"), unique=True, index=True
    )
    label: Mapped[str] = mapped_column(String(16))
    score: Mapped[float] = mapped_column(Float)
    positive_terms: Mapped[int] = mapped_column(default=0)
    negative_terms: Mapped[int] = mapped_column(default=0)
    model_name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    article: Mapped[NewsArticle] = relationship(back_populates="sentiment")
