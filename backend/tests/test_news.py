from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.news import NewsArticle, SentimentScore
from app.news.providers import NewsItem
from app.news.sentiment import analyze_sentiment
from app.news.service import canonicalize_url, extract_event_tags, list_news, sentiment_summary, sync_company_news


@pytest.fixture
def db_session():
    import app.models  # register all ORM tables before creating the test schema
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


class StubNewsProvider:
    name = "stub_news"

    def __init__(self, items):
        self.items = items
        self.query = None

    def search(self, query, limit=25):
        self.query = query
        return self.items[:limit]


def test_financial_lexicon_sentiment_labels():
    assert analyze_sentiment("Company reports strong growth and profit")['label'] == "positive"
    assert analyze_sentiment("Company warns of losses and decline")['label'] == "negative"
    assert analyze_sentiment("Company announces quarterly results")['label'] == "neutral"


def test_event_extraction_tags_common_financial_headlines():
    tags = extract_event_tags("Company quarterly results beat estimates; board approves dividend")
    assert "earnings" in tags
    assert "dividend_or_buyback" in tags
    assert "management" in tags


def test_canonical_url_removes_tracking_parameters():
    assert canonicalize_url("HTTPS://Example.com/story/?utm_source=x&ref=home#top") == \
        "https://example.com/story?ref=home"


def test_sync_persists_sentiment_and_deduplicates(db_session):
    stamp = datetime(2026, 12, 10, tzinfo=timezone.utc)
    items = [
        NewsItem("Company reports strong growth", "https://news.test/a?utm_source=x", "news.test", stamp, "English"),
        NewsItem("Company reports strong growth", "https://news.test/a", "news.test", stamp, "English"),
        NewsItem("Company faces losses and decline", "https://news.test/b", "news.test", stamp, "English"),
    ]
    provider = StubNewsProvider(items)
    result = sync_company_news(db_session, provider, "ABC", "ABC Limited", limit=10)
    assert '"ABC Limited"' in provider.query
    assert result["inserted"] == 2
    assert result["duplicates_skipped"] == 1
    rows = list_news(db_session, "ABC")
    assert len(rows) == 2
    assert rows[0].sentiment is not None
    assert rows[0].event_tags == []
    assert db_session.scalar(select(NewsArticle).where(NewsArticle.symbol == "ABC")) is not None
    assert db_session.query(SentimentScore).count() == 2


def test_sentiment_summary_empty_is_explicit(db_session):
    summary = sentiment_summary(db_session, "MISSING")
    assert summary["article_count"] == 0
    assert summary["average_sentiment"] is None


def test_gdelt_provider_parses_first_seen_and_skips_bad_dates(monkeypatch):
    import json
    from io import BytesIO
    from app.news.providers import GdeltNewsProvider

    payload = {"articles": [
        {"title": "Valid headline", "url": "https://example.test/a", "domain": "example.test",
         "seendate": "20261210T120000Z", "language": "English"},
        {"title": "Bad date", "url": "https://example.test/b", "seendate": "unknown"},
    ]}

    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return json.dumps(payload).encode()

    monkeypatch.setattr("app.news.providers.urlopen", lambda request, timeout: FakeResponse())
    results = GdeltNewsProvider().search('"ABC Limited"', limit=10)
    assert len(results) == 1
    assert results[0].timestamp_type == "source_first_seen"
    assert results[0].published_at == datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def test_sentiment_model_setting_reads_explicit_environment_name(monkeypatch):
    from app.core.config import Settings
    monkeypatch.setenv("STOCKMIND_SENTIMENT_MODEL", "finbert")
    assert Settings(_env_file=None).sentiment_model == "finbert"


def test_assistant_offline_mode_returns_education_without_market_claims(db_session, monkeypatch):
    from app.assistant.service import chat
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_provider", "none")
    result = chat(db_session, message="Explain RSI", symbols=[], exchange="NSE",
                  mode="beginner", conversation_id=None)
    assert result["llm_enabled"] is False
    assert "Relative Strength Index" in result["answer"]
    assert result["sources"] == []
    assert result["conversation_id"]


def test_assistant_retrieves_market_facts_and_persists_conversation(db_session, monkeypatch):
    from datetime import datetime, timezone
    from app.assistant.service import chat, get_conversation
    from app.core.config import get_settings
    from app.models.market import MarketBar, Stock

    monkeypatch.setattr(get_settings(), "llm_provider", "none")
    stock = Stock(symbol="TST", name="Test Industries", exchange="NSE", currency="INR")
    db_session.add(stock)
    db_session.flush()
    stamp = datetime(2026, 12, 10, tzinfo=timezone.utc)
    db_session.add_all([
        MarketBar(stock_id=stock.id, timestamp=stamp, interval="1d", open=100, high=105,
                  low=99, close=103, volume=1000, provider="fixture", retrieved_at=stamp,
                  data_status="historical"),
        MarketBar(stock_id=stock.id, timestamp=datetime(2026, 12, 11, tzinfo=timezone.utc), interval="1d",
                  open=103, high=108, low=102, close=106, volume=1200, provider="fixture",
                  retrieved_at=datetime(2026, 12, 11, tzinfo=timezone.utc), data_status="historical"),
    ])
    db_session.commit()

    result = chat(db_session, message="What is the latest stored price?", symbols=["TST"],
                  exchange="NSE", mode="analyst", conversation_id=None)
    assert result["data_context_available"] is True
    assert result["instruments"] == ["TST"]
    assert "106.0" in result["answer"]
    assert result["sources"][0]["type"] == "market_data"
    history = get_conversation(db_session, result["conversation_id"])
    assert len(history["messages"]) == 2
    assert history["messages"][0]["role"] == "user"
    assert history["messages"][1]["role"] == "assistant"


def test_assistant_rejects_unknown_conversation(db_session):
    from app.assistant.service import get_conversation
    with pytest.raises(ValueError, match="not found"):
        get_conversation(db_session, "not-a-real-conversation")


def test_assistant_provider_sends_system_and_user_messages(monkeypatch):
    from app.assistant.providers import OpenAICompatibleProvider

    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return {"choices": [{"message": {"content": "Grounded answer [MKT-1]"}}]}

    class FakeClient:
        def __init__(self, timeout):
            assert timeout == 12
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def post(self, url, json, headers):
            assert url == "https://llm.test/v1/chat/completions"
            assert json["messages"][0]["role"] == "system"
            assert json["messages"][1]["content"] == "question"
            assert headers["Authorization"] == "Bearer test-secret"
            return FakeResponse()

    monkeypatch.setattr("app.assistant.providers.httpx.Client", FakeClient)
    result = OpenAICompatibleProvider("https://llm.test/v1", "test-secret", "test-model", 12).generate(
        system_prompt="rules", user_prompt="question"
    )
    assert result.content == "Grounded answer [MKT-1]"
    assert result.model == "test-model"


def test_assistant_status_never_exposes_api_key(monkeypatch):
    from app.api.assistant import assistant_status
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "openai_compatible")
    monkeypatch.setattr(settings, "llm_model", "test-model")
    monkeypatch.setattr(settings, "llm_api_key", "super-secret")
    result = assistant_status()
    assert result["llm_enabled"] is True
    assert result["api_key_configured"] is True
    assert "super-secret" not in str(result)


def test_assistant_unknown_instrument_does_not_invent_price(db_session, monkeypatch):
    from app.assistant.service import chat
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_provider", "none")
    result = chat(db_session, message="What is the current price?", symbols=["NOPE"],
                  exchange="NSE", mode="beginner", conversation_id=None)
    assert "no matching instrument is stored" in result["answer"]
    assert result["sources"] == []
