from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.news.providers import GdeltNewsProvider, NewsProviderError
from app.news.service import list_news, sentiment_summary, sync_company_news

router = APIRouter(prefix="/news", tags=["news-and-sentiment"])
provider = GdeltNewsProvider()


@router.post("/sync")
def sync_news(
    symbol: str = Query(..., min_length=1, max_length=32),
    company_name: str = Query(..., min_length=1, max_length=255),
    limit: int = Query(25, ge=1, le=50),
    db: Session = Depends(get_db),
) -> dict:
    """Discover company-related articles through GDELT and store deduplicated headlines."""
    try:
        return sync_company_news(db, provider, symbol, company_name, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except NewsProviderError as exc:
        db.rollback()
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, f"News ingestion failed: {type(exc).__name__}") from exc


@router.get("")
def get_news(
    symbol: str | None = Query(None, min_length=1, max_length=32),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    articles = list_news(db, symbol=symbol, limit=limit)
    return {
        "count": len(articles),
        "items": [
            {
                "id": row.id,
                "symbol": row.symbol,
                "company_name": row.company_name,
                "title": row.title,
                "url": row.url,
                "source": row.source_name,
                "language": row.language,
                "published_at": row.published_at,
                "timestamp_type": row.timestamp_type,
                "retrieved_at": row.retrieved_at,
                "provider": row.provider,
                "event_tags": row.event_tags or [],
                "sentiment": ({
                    "label": row.sentiment.label,
                    "score": row.sentiment.score,
                    "model": row.sentiment.model_name,
                } if row.sentiment else None),
            }
            for row in articles
        ],
    }


@router.get("/sentiment/{symbol}")
def get_sentiment(symbol: str, db: Session = Depends(get_db)) -> dict:
    return sentiment_summary(db, symbol)
