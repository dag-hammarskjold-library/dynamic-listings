"""
Find-and-replace across veto listing records (per MongoDB field).
"""

from __future__ import annotations

from typing import Any, Callable

from .veto_html_import import VETO_LINK_COLUMNS, VETO_PLAIN_COLUMNS

VETO_BULK_COLUMNS = ("date", "draft", "written_record", "agenda_item", "negative_vote")
VETO_BULK_META = ("Veto_id", "sort_date")
VETO_BULK_LINK_PARTS = ("all", "prefix", "text", "link", "sufix")
VETO_BULK_LANGS = ("en", "fr", "es", "all")


def _lang_suffixes(language: str) -> list[str]:
    lang = (language or "").strip().lower()
    if lang == "all":
        return ["en", "fr", "es"]
    if lang in ("en", "fr", "es"):
        return [lang]
    return []


def resolve_bulk_update_fields(column: str, language: str, part: str) -> list[str]:
    """Return MongoDB field names to search/replace for one bulk-update request."""
    raw = (column or "").strip()
    key = raw.lower().replace(" ", "_")

    if key in ("veto_id",):
        return ["Veto_id"]
    if key in ("sort_date",):
        return ["sort_date"]

    col = key
    if col not in VETO_BULK_COLUMNS:
        return []

    lang_suffixes = _lang_suffixes(language)
    if not lang_suffixes:
        return []

    if col in VETO_PLAIN_COLUMNS:
        return [f"{col}_{lang}" for lang in lang_suffixes]

    if col in VETO_LINK_COLUMNS:
        piece = (part or "all").strip().lower()
        if piece not in VETO_BULK_LINK_PARTS:
            piece = "all"
        names: list[str] = []
        for lang in lang_suffixes:
            if piece in ("all", "prefix"):
                names.append(f"{col}_prefix_{lang}")
            if piece in ("all", "text"):
                names.append(f"{col}_{lang}")
            if piece in ("all", "link"):
                names.append(f"{col}_link_{lang}")
            if piece in ("all", "sufix"):
                names.append(f"{col}_sufix_{lang}")
        return names

    return []


def _replace_substring(value: str, find: str, replace: str) -> tuple[str, bool]:
    haystack = value or ""
    if find not in haystack:
        return haystack, False
    return haystack.replace(find, replace), True


def plan_record_updates(
    record: dict[str, Any],
    field_names: list[str],
    find: str,
    replace: str,
) -> dict[str, tuple[str, str]]:
    """Field name -> (old_value, new_value) for fields that would change."""
    changes: dict[str, tuple[str, str]] = {}
    for name in field_names:
        old = record.get(name) or ""
        if not isinstance(old, str):
            old = str(old)
        new, changed = _replace_substring(old, find, replace)
        if changed:
            changes[name] = (old, new)
    return changes


def _veto_id_conflict(
    record: dict[str, Any],
    new_veto_id: str,
    records: list[dict[str, Any]],
    claimed: dict[str, str],
) -> str | None:
    record_id = str(record.get("_id") or "")
    for other in records:
        other_id = str(other.get("_id") or "")
        if other_id == record_id:
            continue
        other_vid = (other.get("Veto_id") or "").strip()
        if other_vid == new_veto_id:
            return f"Another row already has Veto_id {new_veto_id}."
    if new_veto_id in claimed and claimed[new_veto_id] != record_id:
        return f"Multiple rows would use Veto_id {new_veto_id}."
    return None


def bulk_update_listing(
    records: list[dict[str, Any]],
    *,
    field_names: list[str],
    find: str,
    replace: str,
    apply: bool,
    update_one: Callable[[dict[str, Any], dict[str, str]], None] | None = None,
) -> dict[str, Any]:
    """
    Scan listing records; optionally persist updates via update_one(filter, set_fields).
    """
    find = find or ""
    if not find:
        return {
            "error": "Find value is required.",
            "records_scanned": 0,
            "records_matched": 0,
            "records_updated": 0,
            "fields_updated": 0,
            "preview": [],
            "skipped": [],
        }
    if not field_names:
        return {
            "error": "Invalid column, language, or field selection.",
            "records_scanned": 0,
            "records_matched": 0,
            "records_updated": 0,
            "fields_updated": 0,
            "preview": [],
            "skipped": [],
        }

    preview: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    claimed_veto_ids: dict[str, str] = {}
    field_change_count = 0

    for record in records:
        veto_id = (record.get("Veto_id") or "").strip()
        changes = plan_record_updates(record, field_names, find, replace)
        if not changes:
            continue

        if "Veto_id" in changes:
            new_vid = changes["Veto_id"][1].strip()
            if not new_vid:
                skipped.append({"Veto_id": veto_id, "reason": "Veto_id would become empty after replace."})
                continue
            conflict = _veto_id_conflict(record, new_vid, records, claimed_veto_ids)
            if conflict:
                skipped.append({"Veto_id": veto_id, "reason": conflict})
                continue
            claimed_veto_ids[new_vid] = str(record.get("_id") or "")

        entry = {
            "Veto_id": veto_id,
            "fields": [
                {"name": name, "before": before, "after": after}
                for name, (before, after) in sorted(changes.items())
            ],
        }
        record_id = record.get("_id")
        if record_id is not None:
            entry["_id"] = str(record_id)

        preview.append(entry)
        field_change_count += len(changes)

        if apply and update_one and record_id is not None:
            set_fields = {name: after for name, (_, after) in changes.items()}
            update_one({"_id": record_id}, set_fields)

    return {
        "records_scanned": len(records),
        "records_matched": len(preview),
        "records_updated": len(preview) if apply else 0,
        "fields_updated": field_change_count,
        "preview": preview[:200],
        "preview_truncated": len(preview) > 200,
        "skipped": skipped[:50],
        "skipped_truncated": len(skipped) > 50,
        "dry_run": not apply,
    }