"""Pad single-digit days in display date strings (plain or embedded in longer text)."""

from __future__ import annotations

import re

from .veto_date_pad import pad_veto_date_display

# Day 1-9 before month name (EN + common FR/ES); case-insensitive
_MONTH_NAMES = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
)
EMBEDDED_DATE_RE = re.compile(
    rf"(?<!\d)([1-9])\s+({_MONTH_NAMES})\b",
    re.IGNORECASE,
)


def pad_embedded_single_digit_dates(value: str) -> tuple[str, bool]:
    """Replace every '7 April 2026' style substring with '07 April 2026'."""
    raw = value or ""
    if not raw:
        return raw, False

    changed = False

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        return f"0{match.group(1)} {match.group(2)}"

    new_value = EMBEDDED_DATE_RE.sub(repl, raw)
    return new_value, changed


def pad_date_field_value(value: str) -> tuple[str, bool]:
    """Leading single-digit day, else embedded dates anywhere in the string."""
    new, changed = pad_veto_date_display(value)
    if changed:
        return new, True
    return pad_embedded_single_digit_dates(value)