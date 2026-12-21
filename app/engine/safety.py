"""Safety gate preventing unauthorized real purchases or destructive actions."""

from typing import Any

DESTRUCTIVE_KEYWORDS = {
    "confirm_purchase",
    "submit_payment",
    "delete_account",
    "drop_database",
}

DESTRUCTIVE_PATTERNS = (
    "confirm purchase",
    "real payment",
    "charge card",
    "delete account",
)


def is_destructive_step(
    keyword: str,
    target: str | None = None,
    value: str | None = None,
    options: dict[str, Any] | None = None,
) -> bool:
    """Return True if a step is marked or recognized as destructive."""
    if options and options.get("destructive") is True:
        return True
    if keyword.lower() in DESTRUCTIVE_KEYWORDS:
        return True
    combined = f"{target or ''} {value or ''}".lower()
    return any(pattern in combined for pattern in DESTRUCTIVE_PATTERNS)
