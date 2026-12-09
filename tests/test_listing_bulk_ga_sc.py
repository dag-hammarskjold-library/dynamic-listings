"""Unit tests for GA/SC bulk field resolution and shared listing bulk core."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path


def _load_listing_bulk_stack():
    root = Path(__file__).resolve().parents[1]
    dl_pkg = types.ModuleType("dl")
    dl_pkg.__path__ = [str(root / "dl")]
    sys.modules["dl"] = dl_pkg

    def _load(name: str, relpath: str):
        path = root / "dl" / relpath
        spec = importlib.util.spec_from_file_location(
            f"dl.{name}",
            path,
            submodule_search_locations=dl_pkg.__path__,
        )
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[f"dl.{name}"] = mod
        spec.loader.exec_module(mod)
        return mod

    _load("veto_date_pad", "veto_date_pad.py")
    _load("veto_bulk_update", "veto_bulk_update.py")
    _load("nested_document", "nested_document.py")
    display_date_pad = _load("display_date_pad", "display_date_pad.py")
    listing_bulk_core = _load("listing_bulk_core", "listing_bulk_core.py")
    ga_listing_bulk = _load("ga_listing_bulk", "ga_listing_bulk.py")
    sc_listing_bulk = _load("sc_listing_bulk", "sc_listing_bulk.py")
    return display_date_pad, listing_bulk_core, ga_listing_bulk, sc_listing_bulk


_display, _core, _ga, _sc = _load_listing_bulk_stack()
pad_date_field_value = _display.pad_date_field_value
pad_embedded_single_digit_dates = _display.pad_embedded_single_digit_dates
bulk_update_records = _core.bulk_update_records
fix_date_fields_on_records = _core.fix_date_fields_on_records
resolve_ga_bulk_fields = _ga.resolve_ga_bulk_fields
ga_date_pad_field_paths = _ga.ga_date_pad_field_paths
resolve_sc_bulk_fields = _sc.resolve_sc_bulk_fields
sc_date_pad_field_paths = _sc.sc_date_pad_field_paths


def test_ga_resolve_date_english():
    assert resolve_ga_bulk_fields("date", "en", "all") == ["date_en"]


def test_ga_resolve_meeting_link_url():
    names = resolve_ga_bulk_fields("meeting", "fr", "link")
    assert names == ["Meeting_link_fr"]


def test_ga_date_pad_paths():
    paths = ga_date_pad_field_paths("es")
    assert "date_es" in paths
    assert "Vote_es" in paths


def test_sc_resolve_date_french():
    assert resolve_sc_bulk_fields("date", "fr", "all") == ["date.1.value"]


def test_sc_press_release_all_parts():
    names = resolve_sc_bulk_fields("press_release", "en", "all")
    assert "press_release_text_prefix_en" in names
    assert "press_release_link_en" in names


def test_sc_date_pad_paths():
    assert sc_date_pad_field_paths("en") == ["date.0.value"]


def test_pad_embedded_date_in_meeting_text():
    new, changed = pad_embedded_single_digit_dates("Meeting of 7 April 2026")
    assert changed
    assert "07 April" in new


def test_pad_date_field_value_leading_day():
    new, changed = pad_date_field_value("9 May 2024")
    assert changed
    assert new.startswith("09 ")


def test_bulk_update_nested_sc_date():
    records = [
        {
            "_id": "oid1",
            "listing_id": "sc_2024",
            "date": [{"value": "1 January 2024"}, {"value": ""}, {"value": ""}],
        },
    ]
    result = bulk_update_records(
        records,
        field_paths=["date.0.value"],
        find="January",
        replace="Jan",
        apply=False,
    )
    assert result["records_matched"] == 1
    assert result["preview"][0]["fields"][0]["after"] == "1 Jan 2024"


def test_fix_date_fields_ga_vote():
    records = [{"_id": "g1", "Vote_en": "Adopted 3 March 2020"}]
    result = fix_date_fields_on_records(
        records,
        field_paths=["Vote_en"],
        apply=False,
    )
    assert result["records_matched"] == 1
    assert "03 March" in result["preview"][0]["fields"][0]["after"]