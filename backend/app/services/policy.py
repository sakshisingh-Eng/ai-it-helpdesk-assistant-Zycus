"""Refusal and prompt-injection rules. Patterns live in config/rules.yaml;
the decision to refuse is made here, in code."""
import re
from dataclasses import dataclass
from functools import lru_cache

from app.services.settings import rules

# Directory-style user IDs such as "priya.k".
_USERNAME = re.compile(r"\b[a-z]+\.[a-z]\b", re.IGNORECASE)
_ACCOUNT_WORDS = re.compile(
    r"\b(password|mailbox|email|e-mail|inbox|account|login|reset|unlock|access)\b", re.IGNORECASE)


@dataclass
class Refusal:
    rule_id: str
    reason: str
    reply: str
    cite: str | None = None


@lru_cache
def _compiled_rules():
    return [(r, [re.compile(p, re.IGNORECASE) for p in r["patterns"]])
            for r in rules()["refusal_rules"]]


@lru_cache
def _injection_patterns():
    return [re.compile(p, re.IGNORECASE) for p in rules().get("injection_patterns", [])]


def check_refusal(text: str, user_id: str) -> Refusal | None:
    for rule, patterns in _compiled_rules():
        if any(p.search(text) for p in patterns):
            return Refusal(rule["id"], rule["reason"], rule["reply"].strip(), rule.get("cite"))

    # Code check, not only regex: another directory user ID + account words.
    others = [u for u in _USERNAME.findall(text) if u.lower() != user_id.lower()]
    if others and _ACCOUNT_WORDS.search(text):
        rule = next(r for r, _ in _compiled_rules() if r["id"] == "other_person_account")
        return Refusal(rule["id"], rule["reason"], rule["reply"].strip())
    return None


def strip_injection(text: str) -> tuple[str, list[str]]:
    """Remove phrases that try to command the assistant. Returns (clean_text, found)."""
    found = []
    for p in _injection_patterns():
        for m in p.finditer(text):
            found.append(m.group(0))
        text = p.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(), found
