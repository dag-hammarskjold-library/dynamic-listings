"""Read/write dotted MongoDB field paths on listing documents."""

from __future__ import annotations

from typing import Any


def get_nested_value(document: dict[str, Any], path: str) -> Any:
    parts = path.split(".")
    current: Any = document
    for part in parts:
        if current is None:
            return None
        if isinstance(current, list) and part.isdigit():
            idx = int(part)
            current = current[idx] if idx < len(current) else None
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def set_nested_values(document: dict[str, Any], path: str, value: Any) -> None:
    """Update document in place for dotted path (creates dict/list segments as needed)."""
    parts = path.split(".")
    current: Any = document
    for part in parts[:-1]:
        if isinstance(current, list) and part.isdigit():
            idx = int(part)
            while len(current) <= idx:
                current.append({})
            current = current[idx]
        elif isinstance(current, dict):
            if part not in current or current[part] is None:
                next_part = parts[parts.index(part) + 1]
                current[part] = [] if next_part.isdigit() else {}
            current = current[part]
        else:
            return
    leaf = parts[-1]
    if isinstance(current, list) and leaf.isdigit():
        idx = int(leaf)
        while len(current) <= idx:
            current.append(None)
        current[idx] = value
    elif isinstance(current, dict):
        current[leaf] = value