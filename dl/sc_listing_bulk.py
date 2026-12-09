"""Security Council bulk find/replace and date padding field resolution."""

from __future__ import annotations

SC_LANG_INDEX = {"en": 0, "fr": 1, "es": 2}
SC_BULK_LINK_PARTS = ("all", "prefix", "text", "link", "sufix")


def _lang_suffix(language: str) -> str:
    lang = (language or "en").strip().lower()
    if lang in ("en", "fr", "es"):
        return lang
    return "en"


def _lang_index(language: str) -> int:
    return SC_LANG_INDEX.get(_lang_suffix(language), 0)


def resolve_sc_bulk_fields(column: str, language: str, part: str) -> list[str]:
    raw = (column or "").strip().lower().replace(" ", "_")
    suffix = _lang_suffix(language)
    idx = _lang_index(language)

    if raw == "date":
        return [f"date.{idx}.value"]
    if raw == "topic":
        return [f"topic.{idx}.value"]
    if raw in ("meeting_record", "meeting"):
        if suffix == "en":
            return ["meeting_record_en", "meeting_record_link"]
        return [f"meeting_record_{suffix}", f"meeting_record_link_{suffix}"]

    if raw in ("press_release", "press"):
        piece = (part or "all").strip().lower()
        if piece not in SC_BULK_LINK_PARTS:
            piece = "all"
        names: list[str] = []
        if piece in ("all", "prefix"):
            names.append(f"press_release_text_prefix_{suffix}")
        if piece in ("all", "text"):
            names.append(f"press_release_text_{suffix}")
        if piece in ("all", "link"):
            names.append(f"press_release_link_{suffix}")
        if piece in ("all", "sufix"):
            names.append(f"press_release_text_sufix_{suffix}")
        return names

    return []


def sc_date_pad_field_paths(language: str) -> list[str]:
    idx = _lang_index(language)
    return [f"date.{idx}.value"]


def sc_record_label(record: dict) -> str:
    return (record.get("meeting_record") or record.get("meeting_record_en") or "").strip() or str(
        record.get("_id", ""),
    )