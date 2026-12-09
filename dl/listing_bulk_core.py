"""Shared find/replace and date-padding for listing documents (flat or dotted fields)."""

from __future__ import annotations

from typing import Any, Callable

from .display_date_pad import pad_date_field_value
from .nested_document import get_nested_value
from .veto_bulk_update import plan_record_updates


def bulk_update_records(
    records: list[dict[str, Any]],
    *,
    field_paths: list[str],
    find: str,
    replace: str,
    apply: bool,
    update_one: Callable[[dict[str, Any], dict[str, str]], None] | None = None,
    record_label: Callable[[dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    find = find or ""
    if not find:
        return _empty_result("Find value is required.")
    if not field_paths:
        return _empty_result("Invalid column, language, or field selection.")

    preview: list[dict[str, Any]] = []
    field_change_count = 0

    for record in records:
        flat_for_plan: dict[str, Any] = {}
        for path in field_paths:
            flat_for_plan[path] = get_nested_value(record, path)
            if flat_for_plan[path] is None:
                flat_for_plan[path] = ""

        changes = plan_record_updates(flat_for_plan, field_paths, find, replace)
        if not changes:
            continue

        label = (record_label(record) if record_label else "") or str(record.get("_id", ""))
        entry = {
            "Veto_id": label,
            "fields": [
                {"name": name, "before": before, "after": after}
                for name, (before, after) in sorted(changes.items())
            ],
        }
        if record.get("_id") is not None:
            entry["_id"] = str(record["_id"])
        preview.append(entry)
        field_change_count += len(changes)

        if apply and update_one and record.get("_id") is not None:
            update_one({"_id": record["_id"]}, {k: v for k, (_, v) in changes.items()})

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


def fix_date_fields_on_records(
    records: list[dict[str, Any]],
    *,
    field_paths: list[str],
    apply: bool,
    update_one: Callable[[dict[str, Any], dict[str, str]], None] | None = None,
    record_label: Callable[[dict[str, Any]], str] | None = None,
) -> dict[str, Any]:
    preview: list[dict[str, Any]] = []
    field_change_count = 0

    for record in records:
        changes: dict[str, tuple[str, str]] = {}
        for path in field_paths:
            old = get_nested_value(record, path)
            if old is None:
                old = ""
            if not isinstance(old, str):
                old = str(old)
            new, changed = pad_date_field_value(old)
            if changed:
                changes[path] = (old, new)
        if not changes:
            continue

        label = (record_label(record) if record_label else "") or str(record.get("_id", ""))
        entry = {
            "Veto_id": label,
            "fields": [
                {"name": name, "before": before, "after": after}
                for name, (before, after) in sorted(changes.items())
            ],
        }
        if record.get("_id") is not None:
            entry["_id"] = str(record["_id"])
        preview.append(entry)
        field_change_count += len(changes)

        if apply and update_one and record.get("_id") is not None:
            update_one({"_id": record["_id"]}, {name: after for name, (_, after) in changes.items()})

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


def _empty_result(error: str) -> dict[str, Any]:
    return {
        "error": error,
        "records_scanned": 0,
        "records_matched": 0,
        "records_updated": 0,
        "fields_updated": 0,
        "preview": [],
        "skipped": [],
    }