"""Unit tests for veto bulk find/replace."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_veto_bulk_update():
    import sys
    import types

    root = Path(__file__).resolve().parents[1]
    dl_pkg = types.ModuleType("dl")
    dl_pkg.__path__ = [str(root / "dl")]
    sys.modules["dl"] = dl_pkg

    veto_import_path = root / "dl" / "veto_html_import.py"
    vi_spec = importlib.util.spec_from_file_location(
        "dl.veto_html_import",
        veto_import_path,
        submodule_search_locations=dl_pkg.__path__,
    )
    vi_mod = importlib.util.module_from_spec(vi_spec)
    assert vi_spec.loader is not None
    sys.modules["dl.veto_html_import"] = vi_mod
    vi_spec.loader.exec_module(vi_mod)

    bulk_path = root / "dl" / "veto_bulk_update.py"
    spec = importlib.util.spec_from_file_location(
        "dl.veto_bulk_update",
        bulk_path,
        submodule_search_locations=dl_pkg.__path__,
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["dl.veto_bulk_update"] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _load_veto_bulk_update()
bulk_update_listing = _mod.bulk_update_listing
plan_record_updates = _mod.plan_record_updates
resolve_bulk_update_fields = _mod.resolve_bulk_update_fields


def _sample_record(**extra):
    base = {
        "_id": "rid1",
        "Veto_id": "S/2024/1",
        "listing_id": "sc_veto_list",
        "draft_link_en": "https://undocs.org/en/S/2024/1",
        "draft_en": "S/2024/1",
        "date_en": "1 January 2024",
    }
    base.update(extra)
    return base


def test_resolve_fields_draft_link_english():
    names = resolve_bulk_update_fields("draft", "en", "link")
    assert names == ["draft_link_en"]


def test_resolve_fields_all_languages_negative_vote():
    names = resolve_bulk_update_fields("negative_vote", "all", "all")
    assert names == [
        "negative_vote_en",
        "negative_vote_fr",
        "negative_vote_es",
    ]


def test_plan_record_updates_substring():
    rec = _sample_record()
    changes = plan_record_updates(rec, ["draft_link_en"], "/en/", "/fr/")
    assert "draft_link_en" in changes
    assert changes["draft_link_en"][1] == "https://undocs.org/fr/S/2024/1"


def test_bulk_update_preview_and_apply():
    records = [
        _sample_record(_id="a"),
        _sample_record(_id="b", Veto_id="S/2024/2", draft_link_en="https://undocs.org/en/S/2024/2"),
    ]
    fields = resolve_bulk_update_fields("draft", "en", "link")
    preview = bulk_update_listing(
        records,
        field_names=fields,
        find="undocs.org",
        replace="documents.un.org",
        apply=False,
    )
    assert preview["records_matched"] == 2
    assert len(preview["preview"]) == 2

    applied: list[tuple] = []

    def capture(filter_doc, set_fields):
        applied.append((filter_doc["_id"], set_fields))

    result = bulk_update_listing(
        records,
        field_names=fields,
        find="undocs.org",
        replace="documents.un.org",
        apply=True,
        update_one=capture,
    )
    assert result["records_updated"] == 2
    assert len(applied) == 2
    assert "documents.un.org" in applied[0][1]["draft_link_en"]