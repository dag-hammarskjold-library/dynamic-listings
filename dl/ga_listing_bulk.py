"""GA Resolutions bulk find/replace and date padding field resolution."""

from __future__ import annotations

GA_LINK_COLUMNS = ("Resolution", "Meeting", "Draft_Resolution", "Title")
GA_PLAIN_COLUMNS = ("Plenary", "Agenda_numbers", "date", "Vote")
GA_BULK_LINK_PARTS = ("all", "prefix", "text", "link", "sufix")

COLUMN_ALIASES = {
    "meeting_record_date_vote": "meeting",
    "meeting_record": "meeting",
    "draft": "draft_resolution",
    "draft_resolution": "draft_resolution",
    "agenda": "agenda_numbers",
    "agenda_item": "agenda_numbers",
    "resolution_no": "resolution",
}


def _lang_suffix(language: str) -> str:
    lang = (language or "en").strip().lower()
    if lang in ("en", "fr", "es"):
        return lang
    return "en"


def resolve_ga_bulk_fields(column: str, language: str, part: str) -> list[str]:
    raw = (column or "").strip().lower().replace(" ", "_")
    col = COLUMN_ALIASES.get(raw, raw)
    suffix = _lang_suffix(language)

    if col in GA_PLAIN_COLUMNS:
        if col == "plenary":
            return [f"Plenary_{suffix}"]
        if col == "agenda_numbers":
            return [f"Agenda_numbers_{suffix}"]
        if col == "date":
            return [f"date_{suffix}"]
        if col == "vote":
            return [f"Vote_{suffix}"]

    if col in ("resolution", "meeting", "draft_resolution", "title"):
        base = {
            "resolution": "Resolution",
            "meeting": "Meeting",
            "draft_resolution": "Draft_Resolution",
            "title": "Title",
        }[col]
        piece = (part or "all").strip().lower()
        if piece not in GA_BULK_LINK_PARTS:
            piece = "all"
        names: list[str] = []
        if piece in ("all", "prefix"):
            names.append(f"{base}_prefix_{suffix}")
        if piece in ("all", "text"):
            names.append(f"{base}_{suffix}")
        if piece in ("all", "link"):
            names.append(f"{base}_link_{suffix}")
        if piece in ("all", "sufix"):
            names.append(f"{base}_sufix_{suffix}")
        return names

    return []


def ga_date_pad_field_paths(language: str) -> list[str]:
    """Meeting Record / Date / Vote column fields for the selected language."""
    suffix = _lang_suffix(language)
    return [
        f"Meeting_prefix_{suffix}",
        f"Meeting_{suffix}",
        f"Meeting_sufix_{suffix}",
        f"date_{suffix}",
        f"Vote_{suffix}",
    ]


def ga_record_label(record: dict) -> str:
    return (record.get("Resolution") or record.get("resolution") or "").strip() or str(record.get("_id", ""))