import re
import unicodedata


_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_SSN = re.compile(r"(?<!\d)\d{3}[- ]\d{2}[- ]\d{4}(?!\d)")
_PHONE = re.compile(
    r"(?<!\w)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
)
_LONG_ID = re.compile(r"(?<!\d)\d{8,}(?!\d)")
_URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
_HTML = re.compile(r"<[^>]*>")
_WHITESPACE = re.compile(r"\s+")


def sanitize_narrative(text: str | None) -> str:
    """Normalize complaint text and mask common direct identifiers before use or display."""
    if not text:
        return ""

    normalized = unicodedata.normalize("NFKC", text)
    normalized = _HTML.sub(" ", normalized)
    normalized = _URL.sub(" [redacted-url] ", normalized)
    normalized = _EMAIL.sub(" [redacted-email] ", normalized)
    normalized = _SSN.sub(" [redacted-ssn] ", normalized)
    normalized = _PHONE.sub(" [redacted-phone] ", normalized)
    normalized = _LONG_ID.sub(" [redacted-number] ", normalized)
    return _WHITESPACE.sub(" ", normalized).strip()


def clean_narrative(text: str | None) -> str:
    """Prepare scrubbed text for TF-IDF while preserving financial complaint terminology."""
    sanitized = sanitize_narrative(text).casefold()
    return _WHITESPACE.sub(" ", sanitized).strip()
