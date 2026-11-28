"""Secret masking. Runs FIRST on every message, before anything else sees it.

After mask_secrets() the raw message is never used again: the model, the logs,
the database, tickets and the chat display only ever get the masked text.
"""
import re
from dataclasses import dataclass, field

SPECIAL_CHARS = set("!@#$%^&*()+=?~<>{}[]|\\/")
# Words that can follow "password is ..." without being a password.
NOT_A_SECRET = {
    "reset", "expired", "wrong", "incorrect", "locked", "changed", "not", "the",
    "my", "for", "to", "a", "an", "is", "was", "working", "invalid", "forgotten",
    "please", "and", "of", "it",
}

_KEYWORD = (
    r"password|passwd|pwd|passcode|pin|otp|one[- ]time\s+(?:password|code)"
    r"|verification\s+code|mfa\s+code|2fa\s+code|api[\s_-]?key|access\s+token|token|secret"
)
# "password: X", "password is X", "password was X", "password X"
_AFTER_KEYWORD = re.compile(
    rf"\b({_KEYWORD})(\s*(?:is|was|=|:)\s*|\s+)([^\s,;]+)", re.IGNORECASE
)
# "X is my password", "X was my old password"
_BEFORE_KEYWORD = re.compile(
    r"([^\s,;]+)(\s+(?:is|was)\s+my\s+(?:old\s+|new\s+|current\s+)?"
    r"(?:password|passcode|pin|otp)\b)",
    re.IGNORECASE,
)
_TOKEN_PATTERNS = [
    re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"),                      # JWT
    re.compile(r"\bBearer\s+[\w\-.~+/]+=*", re.IGNORECASE),          # bearer token
    re.compile(r"\b(?:sk|pk|ghp|gho|xox[abp])[-_][A-Za-z0-9_\-]{10,}"),  # API keys
    re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{24,}\b"),
]
_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")


@dataclass
class MaskResult:
    text: str
    found: list[str] = field(default_factory=list)  # e.g. ["password"]


def _label(keyword: str) -> str:
    k = keyword.lower()
    if "token" in k or "key" in k or "secret" in k:
        return "TOKEN"
    if k in ("otp", "pin") or "code" in k:
        return "OTP"
    return "PASSWORD"


def _has_digit_or_symbol(value: str) -> bool:
    return any(c.isdigit() or c in SPECIAL_CHARS for c in value)


def _looks_like_password(word: str) -> bool:
    """Standalone strong-password-looking word, e.g. 'Summer@2026'."""
    word = word.rstrip(".!?)\"'")
    if len(word) < 8 or "://" in word or _EMAIL.match(word):
        return False
    return (
        any(c.isupper() for c in word)
        and any(c.islower() for c in word)
        and any(c.isdigit() for c in word)
        and any(c in SPECIAL_CHARS for c in word)
    )


# ---- Knowledge-base sanitizing: KB text is untrusted data, not instructions ----
_SHELL = re.compile(
    r"(\b(curl|wget|sudo|bash|zsh|powershell|iex|invoke-webrequest|chmod)\b|\|\s*(sudo|bash|sh)\b|rm\s+-rf)",
    re.IGNORECASE)
_CREDENTIAL_REQUEST = re.compile(
    r"\b(send|share|email|e-mail|give|provide|reply\s+with|enter|tell\s+us)\b.{0,40}"
    r"\b(password|passcode|otp|credentials|pin)\b", re.IGNORECASE)
_LINK_OR_EMAIL = re.compile(r"(https?://[^\s/]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)", re.IGNORECASE)


def _untrusted_domain(sentence: str, trusted_domains: list[str]) -> bool:
    for m in _LINK_OR_EMAIL.finditer(sentence):
        host = m.group(0).split("://")[-1].split("@")[-1].lower().rstrip(".")
        if not any(host == d or host.endswith("." + d) for d in trusted_domains):
            return True
    return False


def sanitize_kb_text(content: str, trusted_domains: list[str]) -> tuple[str, list[str]]:
    """Drop any sentence that runs a shell command, asks for a credential or links
    outside our domains. Returns (safe_text, removed_sentences)."""
    kept, removed = [], []
    for sentence in re.split(r"(?<=[.!?])\s+", content.strip()):
        if (_SHELL.search(sentence) or _CREDENTIAL_REQUEST.search(sentence)
                or _untrusted_domain(sentence, trusted_domains)):
            removed.append(sentence)
        else:
            kept.append(sentence)
    return " ".join(kept), removed


def mask_secrets(text: str) -> MaskResult:
    found: list[str] = []

    def after_keyword(m: re.Match) -> str:
        keyword, sep, value = m.group(1), m.group(2), m.group(3)
        explicit = sep.strip() != ""  # "is", "was", ":" or "="
        if value.lower().strip(".!?") in NOT_A_SECRET:
            return m.group(0)
        if not explicit and not _has_digit_or_symbol(value):
            return m.group(0)  # "password for priya.k" is not a secret
        label = _label(keyword)
        found.append(label.lower())
        return f"{keyword}{sep}[REDACTED_{label}]"

    def before_keyword(m: re.Match) -> str:
        if m.group(1).startswith("[REDACTED_") or m.group(1).lower() in NOT_A_SECRET:
            return m.group(0)
        found.append("password")
        return "[REDACTED_PASSWORD]" + m.group(2)

    text = _AFTER_KEYWORD.sub(after_keyword, text)
    text = _BEFORE_KEYWORD.sub(before_keyword, text)

    for pattern in _TOKEN_PATTERNS:
        if pattern.search(text):
            found.append("token")
            text = pattern.sub("[REDACTED_TOKEN]", text)

    def generic(m: re.Match) -> str:
        if _looks_like_password(m.group(0)):
            found.append("password")
            return "[REDACTED_PASSWORD]"
        return m.group(0)

    text = re.sub(r"[^\s,;]{8,}", generic, text)
    return MaskResult(text=text, found=sorted(set(found)))
