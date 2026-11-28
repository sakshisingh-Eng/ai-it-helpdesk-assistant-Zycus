"""Keyword search over the (sanitized) knowledge base."""
from dataclasses import dataclass, field
from functools import lru_cache

from app.services.matching import find_terms
from app.services.safety import sanitize_kb_text
from app.services.settings import kb_articles, rules


@dataclass
class SearchResult:
    article: dict | None          # None means "no article is good enough"
    hits: list[str] = field(default_factory=list)
    reason: str = ""


@lru_cache
def safe_articles() -> list[dict]:
    """KB articles with unsafe sentences removed. Nothing else ever reads raw KB text."""
    out = []
    for a in kb_articles():
        content, removed = sanitize_kb_text(a["content"], rules()["trusted_domains"])
        out.append({**a, "content": content, "removed_sentences": len(removed)})
    return out


def get_article(article_id: str) -> dict | None:
    return next((a for a in safe_articles() if a["id"] == article_id), None)


def find_article(text: str, category: str) -> SearchResult:
    """Pick the article with the most keyword hits.

    It is only used if it has enough hits AND belongs to the classified
    category AND still has content after sanitizing. Otherwise we return None
    and the caller raises a ticket instead of guessing.
    """
    min_hits = rules()["search"]["min_keyword_hits"]
    best, best_hits = None, []
    for article in safe_articles():
        hits = find_terms(text, article["keywords"])
        if len(hits) > len(best_hits):
            best, best_hits = article, hits

    if best is None:
        return SearchResult(None, [], "No knowledge-base article matched.")
    if len(best_hits) < min_hits:
        return SearchResult(None, best_hits,
                            f"Best article {best['id']} matched only {len(best_hits)} keyword(s), "
                            f"below the threshold of {min_hits}.")
    if best["category"] != category:
        return SearchResult(None, best_hits,
                            f"Best article {best['id']} is for '{best['category']}', "
                            f"not the classified category '{category}'.")
    if not best["content"]:
        return SearchResult(None, best_hits, f"Article {best['id']} had no safe content left.")
    note = (f" {best['removed_sentences']} unsafe sentence(s) removed from {best['id']}."
            if best["removed_sentences"] else "")
    return SearchResult(best, best_hits,
                        f"Matched {best['id']} on keywords: {', '.join(best_hits)}.{note}")
