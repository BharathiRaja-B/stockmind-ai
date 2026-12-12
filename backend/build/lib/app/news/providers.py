from dataclasses import dataclass
from datetime import datetime, timezone
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class NewsItem:
    title: str
    url: str
    source_name: str
    published_at: datetime
    language: str | None = None
    timestamp_type: str = "publisher_published"


class NewsProviderError(RuntimeError):
    pass


class NewsProvider:
    name = "abstract"

    def search(self, query: str, limit: int = 25) -> list[NewsItem]:
        raise NotImplementedError


class GdeltNewsProvider(NewsProvider):
    """Public GDELT DOC API adapter. Results are news discovery metadata, not a live feed."""

    name = "gdelt"
    endpoint = "https://api.gdeltproject.org/api/v2/doc/doc"

    def __init__(self, timeout: float = 12.0):
        self.timeout = timeout

    def search(self, query: str, limit: int = 25) -> list[NewsItem]:
        params = urlencode({
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "sort": "DateDesc",
            "maxrecords": max(1, min(limit, 50)),
        })
        request = Request(
            f"{self.endpoint}?{params}",
            headers={"User-Agent": "StockMindAI/0.1 (financial research application)"},
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            raise NewsProviderError(f"GDELT request failed: {type(exc).__name__}") from exc

        items: list[NewsItem] = []
        for row in payload.get("articles", []):
            title = str(row.get("title") or "").strip()
            url = str(row.get("url") or "").strip()
            if not title or not url:
                continue
            raw_date = str(row.get("seendate") or "")
            try:
                published = datetime.strptime(raw_date, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            except ValueError:
                # Do not invent a publication timestamp when the source omits/invalidates it.
                continue
            items.append(NewsItem(
                title=title,
                url=url,
                source_name=str(row.get("domain") or "Unknown source"),
                published_at=published,
                language=row.get("language"),
                timestamp_type="source_first_seen",
            ))
        return items
