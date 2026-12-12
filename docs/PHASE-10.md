# Phase 10 — News & Sentiment Intelligence

## Implemented

- Provider abstraction with a public GDELT DOC API adapter.
- Company/symbol query-based news discovery for English-language articles.
- Persisted source-attributed headlines with source domain, original URL, provider, language, retrieval time, and timestamp semantics.
- URL canonicalization (tracking parameters/fragments removed) and per-symbol URL/title deduplication.
- Separate `news_articles` and `sentiment_scores` relational tables.
- Lightweight financial event tagging (earnings, M&A, regulatory, litigation, analyst ratings, dividends/buybacks, management, and capital/debt headlines). Tags are search cues, not verified facts.
- Transparent financial lexicon sentiment baseline (positive/negative/neutral and signed score).
- Optional local-only ProsusAI/FinBERT inference. It is opt-in, requires the `news-nlp` extra and pre-cached model weights, and does not download model weights implicitly. If unavailable, ingestion explicitly records the lexicon fallback model name.
- News listing and sentiment summary endpoints.
- Frontend news discovery workflow, source-linked headlines, sentiment counts, and methodology disclaimers.

## API

Discover company news (provider access requires internet connectivity):

```bash
curl -X POST 'http://localhost:8000/api/news/sync?symbol=RELIANCE&company_name=Reliance%20Industries&limit=25'
```

List stored headlines:

```bash
curl 'http://localhost:8000/api/news?symbol=RELIANCE&limit=50'
```

Get sentiment summary:

```bash
curl 'http://localhost:8000/api/news/sentiment/RELIANCE'
```

## Sentiment configuration

Default, no model downloads required:

```env
STOCKMIND_SENTIMENT_MODEL=lexicon
```

Optional FinBERT, only after installing dependencies and caching `ProsusAI/finbert` locally:

```bash
cd backend
pip install -e '.[news-nlp]'
```

```env
STOCKMIND_SENTIMENT_MODEL=finbert
```

The application loads FinBERT with `local_files_only=True`. If weights or dependencies are unavailable, the saved record identifies the lexical fallback. FinBERT is headline-level classification, not a prediction of stock returns.

## Data integrity and limitations

- GDELT is a public news discovery index; coverage, latency, and article availability are not guaranteed. This is not a real-time market news feed.
- GDELT `seendate` is stored as a `source_first_seen` timestamp. It must not be interpreted as the publisher's verified publication timestamp.
- The application stores headline metadata and links, not copyrighted full article text.
- Company association is based on a quoted company-name/ticker search. Search matches can still be irrelevant; users should verify the linked source.
- Duplicate detection is per symbol, using canonical URL or normalized title hash. The same story may be associated with multiple instruments independently.
- The default financial lexicon is a deterministic baseline, not a trained NLP model. It can miss context, negation, sarcasm, and nuanced financial language.
- Sentiment does not independently generate a BUY/SELL signal and is not a recommendation or probability of price movement.
- No live GDELT request was part of automated tests. Provider connectivity must be verified in the user's runtime environment.

## Verification

`pytest -q`: 37 passed. Tests cover sentiment labels, URL canonicalization, per-symbol deduplication, persistence, summary behavior, and GDELT timestamp parsing. Python compilation passed. Frontend production build remains unverified because npm dependencies are not installed in this workspace.
