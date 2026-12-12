import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.news import NewsArticle, SentimentScore
from app.news.providers import NewsProvider
from app.news.sentiment import analyze_sentiment, analyze_with_finbert


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(("utm_", "fbclid", "gclid"))])
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def title_digest(title: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_event_tags(title: str) -> list[str]:
    """Lightweight headline event taxonomy; tags are clues, not verified event facts."""
    text = title.lower()
    patterns = {
        "earnings": ("earnings", "quarterly results", "revenue", "profit", "guidance"),
        "merger_acquisition": ("acquisition", "acquires", "merger", "takeover", "buyout"),
        "regulatory": ("regulator", "regulatory", "approval", "approved", "sebi", "sec filing"),
        "litigation": ("lawsuit", "court", "legal action", "investigation", "probe"),
        "analyst_rating": ("price target", "downgrade", "upgrade", "analyst rating"),
        "dividend_or_buyback": ("dividend", "buyback", "share repurchase"),
        "management": ("ceo", "chief executive", "resigns", "appointed", "board"),
        "capital_raise_or_debt": ("fundraising", "raises capital", "bond issue", "debt", "rights issue"),
    }
    return [tag for tag, terms in patterns.items() if any(term in text for term in terms)]


def sync_company_news(
    db: Session, provider: NewsProvider, symbol: str, company_name: str, limit: int = 25
) -> dict:
    symbol = symbol.upper().strip()
    company_name = company_name.strip()
    if not symbol or not company_name:
        raise ValueError("Both symbol and company_name are required for company-specific news search.")
    # Search term is quoted to reduce unrelated ticker collisions; association remains search-based.
    query = f'"{company_name}" OR "{symbol}" sourcelang:english'
    items = provider.search(query, limit=limit)
    inserted = 0
    duplicates = 0
    for item in items:
        canonical = canonicalize_url(item.url)
        digest = title_digest(item.title)
        exists = db.scalar(select(NewsArticle.id).where(
            NewsArticle.symbol == symbol,
            (NewsArticle.canonical_url == canonical) | (NewsArticle.title_hash == digest),
        ))
        if exists:
            duplicates += 1
            continue
        article = NewsArticle(
            symbol=symbol,
            company_name=company_name,
            title=item.title[:1000],
            url=item.url,
            canonical_url=canonical,
            title_hash=digest,
            source_name=item.source_name[:255],
            language=item.language,
            published_at=item.published_at,
            timestamp_type=item.timestamp_type,
            provider=provider.name,
            event_tags=extract_event_tags(item.title),
        )
        # FinBERT is opt-in and requires pre-cached weights; otherwise use the transparent baseline.
        from app.core.config import get_settings
        if get_settings().sentiment_model.lower() == "finbert":
            try:
                score = analyze_with_finbert(item.title)
            except RuntimeError:
                score = analyze_sentiment(item.title)
                score["model_name"] = "financial_lexicon_v1 (FinBERT unavailable; fallback)"
        else:
            score = analyze_sentiment(item.title)
        article.sentiment = SentimentScore(**score)
        db.add(article)
        inserted += 1
    db.commit()
    return {
        "symbol": symbol,
        "company_name": company_name,
        "provider": provider.name,
        "data_status": "third_party_news_discovery",
        "fetched": len(items),
        "inserted": inserted,
        "duplicates_skipped": duplicates,
        "sentiment_methods": sorted({
            row[0] for row in db.execute(
                select(SentimentScore.model_name)
                .join(NewsArticle, SentimentScore.article_id == NewsArticle.id)
                .where(NewsArticle.symbol == symbol)
            ).all()
        }),
    }


def list_news(db: Session, symbol: str | None = None, limit: int = 50) -> list[NewsArticle]:
    query = select(NewsArticle).options(joinedload(NewsArticle.sentiment))
    if symbol:
        query = query.where(NewsArticle.symbol == symbol.upper())
    return list(db.scalars(query.order_by(NewsArticle.published_at.desc()).limit(limit)).unique())


def sentiment_summary(db: Session, symbol: str) -> dict:
    rows = list(db.scalars(
        select(NewsArticle).options(joinedload(NewsArticle.sentiment))
        .where(NewsArticle.symbol == symbol.upper())
        .order_by(NewsArticle.published_at.desc()).limit(100)
    ).unique())
    scores = [row.sentiment.score for row in rows if row.sentiment is not None]
    counts = {label: sum(1 for row in rows if row.sentiment and row.sentiment.label == label)
              for label in ("positive", "negative", "neutral")}
    return {
        "symbol": symbol.upper(),
        "article_count": len(rows),
        "sentiment_counts": counts,
        "average_sentiment": round(sum(scores) / len(scores), 4) if scores else None,
        "methods": sorted({row.sentiment.model_name for row in rows if row.sentiment}),
        "interpretation": "Headline-only lexical score; not a recommendation or probability of price movement.",
    }
