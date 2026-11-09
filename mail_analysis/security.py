from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\w)\+?(?:\d[\s().-]*){9,15}\d(?!\w)")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]*?){13,19}(?!\d)")
STREET_RE = re.compile(
    r"\b\d{1,6}\s+(?:[\w.'-]+\s+){0,5}"
    r"(?:street|st|road|rd|avenue|ave|boulevard|blvd|lane|ln|drive|dr|"
    r"court|ct|way|parkway|pkwy)\b(?:[,\s]+[\w .'-]+)?",
    re.IGNORECASE,
)
NAME_GREETING_RE = re.compile(
    r"(?im)(\b(?:dear|hi|hello|attention)\s+)([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})"
)
PERSON_NAME_RE = re.compile(r"\b[A-Z][a-z]{1,30}\s+[A-Z][a-z]{1,30}\b")


def sanitize_for_cloud(text: str, known_names: list[str] | None = None) -> str:
    """Redact common direct identifiers and names found in message headers."""
    sanitized = text
    for name in sorted(set(known_names or []), key=len, reverse=True):
        if name.strip():
            sanitized = re.sub(re.escape(name.strip()), "[NAME]", sanitized, flags=re.IGNORECASE)
    sanitized = CARD_RE.sub("[PAYMENT_NUMBER]", sanitized)
    sanitized = PHONE_RE.sub("[PHONE]", sanitized)
    sanitized = STREET_RE.sub("[ADDRESS]", sanitized)
    sanitized = PERSON_NAME_RE.sub("[NAME]", sanitized)
    sanitized = NAME_GREETING_RE.sub(r"\1[NAME]", sanitized)
    sanitized = EMAIL_RE.sub("[EMAIL]", sanitized)
    return sanitized


def validate_output_directory(path_text: str) -> Path:
    raw = Path(path_text.strip()).expanduser()
    if not path_text.strip():
        raise ValueError("Choose a destination folder before starting an analysis.")
    if ".." in raw.parts:
        raise ValueError("Parent-directory segments (..) are not allowed in the destination.")
    resolved = raw.resolve()
    if resolved == Path(resolved.anchor):
        raise ValueError("Choose a folder below the filesystem root.")
    if resolved.exists() and not resolved.is_dir():
        raise ValueError("The destination exists but is not a folder.")
    return resolved


def validate_lm_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("LM Studio endpoint must be a valid HTTP or HTTPS URL.")
    return endpoint.rstrip("/")
