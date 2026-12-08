from __future__ import annotations

import hashlib
import re
from typing import Any


_CATEGORY_KEYWORDS = (
    ("central_bank", ("fomc", "federal open market committee", "fed funds", "federal funds",
                      "fed rate", "discount rate", "interest rate", "monetary policy", "rate decision")),
    ("inflation", ("inflation", "consumer price", "producer price", "cpi", "pce", "price index")),
    ("labor", ("payroll", "employment", "unemployment", "jobless", "wage", "labor market")),
    ("growth", ("gdp", "recession", "economic growth", "retail sales", "industrial production")),
    ("financial_stability", ("bank failure", "banking crisis", "liquidity", "credit stress", "financial stability")),
    ("geopolitics", ("war", "sanction", "military", "invasion", "geopolitical", "ceasefire")),
    ("commodities", ("gold", "crude oil", "oil prices", "energy supply", "supply disruption", "opec")),
    ("fiscal_policy", ("tariff", "debt ceiling", "government shutdown", "tax", "fiscal policy")),
)

_HIGH_IMPORTANCE_CATEGORIES = {
    "central_bank",
    "inflation",
    "labor",
    "financial_stability",
    "geopolitics",
}
_HIGH_IMPORTANCE_KEYWORDS = (
    "fomc", "rate decision", "interest rate", "inflation", "consumer price", "cpi",
    "pce", "nonfarm payroll", "unemployment rate", "gdp", "sanction", "ceasefire",
    "bank failure", "financial stability", "invasion", "military action", "war",
)
_STOP_WORDS = {
    "about", "after", "amid", "and", "are", "for", "from", "has", "have", "into",
    "its", "more", "new", "over", "says", "that", "the", "their", "this", "with",
}


def normalize_headline(value: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", value.casefold())
    return " ".join(token for token in tokens if token not in _STOP_WORDS)


def headline_similarity(left: str, right: str) -> float:
    left_tokens = set(normalize_headline(left).split())
    right_tokens = set(normalize_headline(right).split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def event_identifier(headline: str, published_at: str | None = None) -> str:
    day = (published_at or "")[:10]
    normalized = normalize_headline(headline)
    digest = hashlib.sha256(f"{normalized}:{day}".encode("utf-8")).hexdigest()
    return f"evt_{digest[:24]}"


def classify_event(article: dict[str, Any]) -> dict[str, str]:
    headline = str(article.get("headline") or "")
    summary = str(article.get("summary") or "")
    text = f"{headline} {summary}".casefold()
    category = "other"
    for candidate, keywords in _CATEGORY_KEYWORDS:
        if any(keyword in text for keyword in keywords):
            category = candidate
            break
    source_type = "official" if article.get("source_type") == "official" else "secondary"
    return {
        "category": category,
        "importance": "high" if (
            category in _HIGH_IMPORTANCE_CATEGORIES
            and any(keyword in text for keyword in _HIGH_IMPORTANCE_KEYWORDS)
        ) else (
            "medium" if category != "other" else "unknown"
        ),
        "status": "official_update" if source_type == "official" else "unverified",
        "source_type": source_type,
        "verification_status": "official_publisher" if source_type == "official" else "unverified",
    }
