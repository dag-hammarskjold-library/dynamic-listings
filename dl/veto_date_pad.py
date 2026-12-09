"""
Pad single-digit days in veto date display fields (e.g. 7 April 2026 -> 07 April 2026).
"""

from __future__ import annotations

import re
from typing import Any, Callable

BR_TAG_RE = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")

def veto_date_field_name(language: str) -> str | None:
    lang = (language or "").strip().lower()
    if lang in ("en", "fr", "es"):
        return f"date_{lang}"
    if lang in ("EN", "FR", "ES"):
        return f"date_{lang.lower()}"
    return None


def pad_veto_date_display(value: str) -> tuple[str, bool]:
    """Return (new_value, changed). Only pads when day is 1-9 at start (after optional whitespace)."""
    raw = value or ""
    if not raw:
        return raw, False

    plain = TAG_RE.sub("", raw)
    plain = BR_TAG_RE.sub(" ", plain)
    stripped = plain.lstrip()
    if not re.match(r"^[1-9]\s+", stripped):
        return raw, False

    padded = "0" + stripped[0] + stripped[1:]
    leading = plain[: len(plain) - len(plain.lstrip())]
    new_value = leading + padded
    if new_value == raw:
        return raw, False
    return new_value, True


def fix_veto_listing_dates(
    records: list[dict[str, Any]],
    *,
    field_name: str,
    apply: bool,
    update_one: Callable[[dict[str, Any], dict[str, str]], None] | None = None,
) -> dict[str, Any]:
    preview: list[dict[str, Any]] = []
    field_change_count = 0

    for record in records:
        veto_id = (record.get("Veto_id") or "").strip()
        old = record.get(field_name) or ""
        if not isinstance(old, str):
            old = str(old)
        new, changed = pad_veto_date_display(old)
        if not changed:
            continue

        record_id = record.get("_id")
        entry = {
            "Veto_id": veto_id,
            "fields": [{"name": field_name, "before": old, "after": new}],
        }
        if record_id is not None:
            entry["_id"] = str(record_id)
        preview.append(entry)
        field_change_count += 1

        if apply and update_one and record_id is not None:
            update_one({"_id": record_id}, {field_name: new})

    return {
        "records_scanned": len(records),
        "records_matched": len(preview),
        "records_updated": len(preview) if apply else 0,
        "fields_updated": field_change_count,
        "preview": preview[:200],
        "preview_truncated": len(preview) > 200,
        "skipped": [],
        "dry_run": not apply,
    }