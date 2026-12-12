import re
from functools import lru_cache


POSITIVE = {
    "beat", "beats", "bullish", "buyback", " ზრდ", "gain", "gains", "growth", "improve",
    "improved", "improvement", "outperform", "profit", "profitable", "rally",
    "record", "strong", "upgrade", "upgraded", "surge", "surges", "positive",
    "exceeds", "exceeded", "expansion", "partnership", "approval", "approved",
}
NEGATIVE = {
    "bearish", "crash", "decline", "declines", "downgrade", "downgraded", "drop", "drops",
    "fall", "falls", "loss", "losses", "miss", "missed", "negative", "plunge",
    "plunges", "risk", "scandal", "weak", "warning", "lawsuit", "probe", "fraud",
    "default", "debt", "cuts", "cut", "layoff", "layoffs", "investigation", "fine",
}


def analyze_sentiment(text: str) -> dict:
    """Transparent finance lexicon baseline; not a trained language model."""
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    positive = sum(token in POSITIVE for token in tokens)
    negative = sum(token in NEGATIVE for token in tokens)
    total = positive + negative
    score = (positive - negative) / total if total else 0.0
    label = "positive" if score >= 0.2 else "negative" if score <= -0.2 else "neutral"
    return {
        "label": label,
        "score": round(float(score), 4),
        "positive_terms": positive,
        "negative_terms": negative,
        "model_name": "financial_lexicon_v1",
    }


@lru_cache(maxsize=1)
def _load_finbert_pipeline():
    """Load locally cached weights once; never downloads model weights implicitly."""
    try:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline
    except ImportError as exc:
        raise RuntimeError("Install the optional news-nlp dependencies to use FinBERT.") from exc
    model_id = "ProsusAI/finbert"
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_id, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(model_id, local_files_only=True)
    except OSError as exc:
        raise RuntimeError(
            "FinBERT is not cached locally. Download/cache ProsusAI/finbert before enabling it."
        ) from exc
    return pipeline("text-classification", model=model, tokenizer=tokenizer, device=-1)


def analyze_with_finbert(text: str) -> dict:
    """Run locally cached ProsusAI/finbert weights for headline sentiment."""
    classifier = _load_finbert_pipeline()
    result = classifier(text[:2000], truncation=True)[0]
    label = str(result["label"]).lower()
    confidence = float(result["score"])
    signed = confidence if label == "positive" else -confidence if label == "negative" else 0.0
    return {
        "label": label,
        "score": round(signed, 4),
        "positive_terms": 0,
        "negative_terms": 0,
        "model_name": "ProsusAI/finbert",
    }
