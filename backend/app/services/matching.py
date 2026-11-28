"""Whole-word / whole-phrase matching, so "print" never matches "fingerprint"."""
import re
from functools import lru_cache


@lru_cache(maxsize=2048)
def _pattern(term: str) -> re.Pattern:
    # (?<!\w) and (?!\w) mean: no letter/digit/underscore right before or after.
    body = re.escape(term.lower()).replace(r"\ ", r"\s+")
    return re.compile(r"(?<!\w)" + body + r"(?!\w)", re.IGNORECASE)


def find_terms(text: str, terms: list[str]) -> list[str]:
    """Return the terms that appear in text as whole words/phrases."""
    return [t for t in terms if _pattern(t).search(text)]
