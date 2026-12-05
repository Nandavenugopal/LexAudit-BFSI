"""Shared helpers for regulatory citation verification."""

import re
from urllib.parse import urlparse


def normalize_text(value):
    """Normalize whitespace and case for exact-source quote comparison."""
    return " ".join(str(value or "").split()).casefold()


def is_official_ecfr_url(value):
    """Accept official HTTPS eCFR Title 12 section URLs."""
    if not isinstance(value, str):
        return False

    try:
        parsed = urlparse(value)
    except ValueError:
        return False

    if parsed.scheme != "https" or parsed.netloc.lower() != "www.ecfr.gov":
        return False

    if parsed.query or parsed.fragment:
        return False

    return bool(
        re.fullmatch(
            r"/on/\d{4}-\d{2}-\d{2}/title-12/section-\d{4}(?:\.|-)\d+(?:-[a-z0-9-]+)?",
            parsed.path,
            flags=re.IGNORECASE,
        )
    )


def extract_part_number(cfr_citation):
    """Extract the Title 12 CFR part number from a citation."""
    if not isinstance(cfr_citation, str):
        return None

    match = re.fullmatch(
        r"\s*12\s+CFR\s+(\d{4})\.\d+[a-z]?\s*",
        cfr_citation,
        flags=re.IGNORECASE,
    )
    return match.group(1) if match else None
