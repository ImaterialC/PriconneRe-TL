#!/usr/bin/env python3
"""Deterministic unit_name composer from glossary.json v3 (never LLM-routed).

Composes English display names from:
  1. unit_overrides (exact 6-digit unit_id match, e.g., 112501 -> 'Rin (Deremas)')
  2. non_playable_units (exact 6-digit unit_id match, e.g., 906802 -> 'Akira')
  3. entries (category == 'character' + category == 'variant')
"""

from __future__ import annotations

import json
import re
from pathlib import Path

if __package__:
    from .catalog import rule_view
else:
    from catalog import rule_view

from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GLOSSARY = REPO_ROOT / "docs" / "glossary"

UNIT_VARIANT_RE = re.compile(r"^(.+?)[（(](.+)[）)]$")


def normalize_jp_key(value: str) -> str:
    """Normalize JP character/variant keys across full-width/ASCII ampersands and spacing."""
    value = value.replace("＆", "&")
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"\s*&\s*", "&", value)


def normalize_variant_jp(value: str) -> str:
    """Normalize variant tags across full-width/ASCII ampersands and spacing."""
    return normalize_jp_key(value)


class UnitNameComposer:
    def __init__(self, glossary_data: Dict[str, Any]) -> None:
        if glossary_data.get("schema_version") != 3:
            raise ValueError(
                f"Expected glossary schema_version == 3, got {glossary_data.get('schema_version')!r}"
            )
        self.unit_overrides: Dict[str, Dict[str, Any]] = glossary_data.get("unit_overrides", {})
        self.non_playable_units: Dict[str, Dict[str, Any]] = glossary_data.get("non_playable_units", {})
        self.char_by_jp: Dict[str, str] = {}
        self.variant_by_jp: Dict[str, str] = {}

        for entry in glossary_data.get("entries", []):
            if entry.get("status", "active") != "active":
                continue
            cat = entry["category"]
            surfaces = [entry["jp"], *entry.get("aliases_jp", [])]
            if cat == "character":
                for s in surfaces:
                    self.char_by_jp.setdefault(normalize_jp_key(s), entry["en"])
            elif cat == "variant":
                for s in surfaces:
                    self.variant_by_jp.setdefault(normalize_variant_jp(s), entry["en"])

    @classmethod
    def from_file(cls, path: Path = DEFAULT_GLOSSARY) -> "UnitNameComposer":
        return cls(rule_view(path))

    def compose(self, jp_unit_name: str, unit_id: Optional[int] = None) -> str:
        """Deterministically compose English unit_name from JP name and optional unit_id."""
        if unit_id is not None:
            uid_key = str(unit_id)
            if uid_key in self.unit_overrides:
                return str(self.unit_overrides[uid_key]["display_en"])
            if uid_key in self.non_playable_units:
                return str(self.non_playable_units[uid_key]["display_en"])

        raw = jp_unit_name.strip()
        m = UNIT_VARIANT_RE.match(raw)
        if m:
            base_jp, var_jp = m.group(1).strip(), m.group(2).strip()
            base_en = self.char_by_jp.get(normalize_jp_key(base_jp))
            var_en = self.variant_by_jp.get(normalize_variant_jp(var_jp))
            if base_en is None:
                raise KeyError(f"Unknown character base name in unit_name: {base_jp!r}")
            if var_en is None:
                raise KeyError(f"Unknown variant tag in unit_name: {var_jp!r}")
            return f"{base_en} ({var_en})"

        norm_raw = normalize_jp_key(raw)
        if norm_raw in self.char_by_jp:
            return self.char_by_jp[norm_raw]
        raise KeyError(f"Unknown unit_name: {raw!r}")
