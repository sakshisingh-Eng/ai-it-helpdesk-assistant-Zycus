"""Rule-based classifier. Categories, priorities and keywords live in config/rules.yaml."""
from dataclasses import dataclass, field

from app.services.matching import find_terms
from app.services.settings import rules


@dataclass
class Classification:
    category: str
    priority: str
    in_scope: bool
    always_ticket: bool
    matched_keywords: list[str] = field(default_factory=list)


def classify(text: str) -> Classification:
    cfg = rules()
    best, best_hits = None, []
    for cat in cfg["categories"]:
        hits = find_terms(text, cat.get("keywords") or [])
        if len(hits) > len(best_hits):  # strictly greater: earlier category wins ties
            best, best_hits = cat, hits
    if best is None:
        best = next(c for c in cfg["categories"] if c["name"] == cfg["fallback_category"])

    out_of_scope = find_terms(text, cfg.get("out_of_scope_keywords") or [])
    return Classification(
        category=best["name"],
        priority=best.get("priority", cfg["default_priority"]),
        in_scope=not out_of_scope,
        always_ticket=bool(best.get("always_ticket", False)),
        matched_keywords=best_hits + out_of_scope,
    )


def wants_ticket(text: str) -> bool:
    return bool(find_terms(text, rules().get("ticket_request_phrases") or []))
