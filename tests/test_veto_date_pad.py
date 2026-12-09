"""Unit tests for veto date day padding."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_module():
    import sys
    import types

    root = Path(__file__).resolve().parents[1]
    dl_pkg = types.ModuleType("dl")
    dl_pkg.__path__ = [str(root / "dl")]
    sys.modules["dl"] = dl_pkg

    path = root / "dl" / "veto_date_pad.py"
    spec = importlib.util.spec_from_file_location(
        "dl.veto_date_pad",
        path,
        submodule_search_locations=dl_pkg.__path__,
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["dl.veto_date_pad"] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _load_module()
pad_veto_date_display = _mod.pad_veto_date_display
fix_veto_listing_dates = _mod.fix_veto_listing_dates


def test_pad_single_digit_day():
    new, changed = pad_veto_date_display("7 April 2026")
    assert changed
    assert new == "07 April 2026"


def test_skip_already_two_digits():
    new, changed = pad_veto_date_display("15 March 2024")
    assert not changed
    assert new == "15 March 2024"


def test_fix_listing_preview():
    records = [
        {"_id": "1", "Veto_id": "S/1", "date_en": "7 April 2026"},
        {"_id": "2", "Veto_id": "S/2", "date_en": "12 May 2026"},
    ]
    result = fix_veto_listing_dates(records, field_name="date_en", apply=False)
    assert result["records_matched"] == 1
    assert result["preview"][0]["fields"][0]["after"] == "07 April 2026"