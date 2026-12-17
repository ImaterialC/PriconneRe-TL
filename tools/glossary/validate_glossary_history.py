"""Repository-only trusted-base comparison for published glossary v3 IDs.

This is not a consumer loader or proof of identity equivalence. Missing IDs
and tombstone reactivation are hard failures; identity-sensitive field changes
are surfaced for human review, not silently interpreted as identity changes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

_IDENTITY_FIELDS = (
    "category", "subtype", "entity_id", "surface_role", "jp", "aliases_jp",
    "en", "plural_en", "gender", "pronoun", "number", "members", "db_ref",
    "voice_id", "replaced_by",
)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def load_snapshot(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_invalid_constant,
    )


def _index(data: Any, label: str, errors: list[str]) -> dict[int, dict]:
    index: dict[int, dict] = {}
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 3:
        errors.append(f"{label}: expected glossary schema_version 3 object.")
        return index
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        errors.append(f"{label}: expected nonempty entries list.")
        return index
    for position, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"{label}: entry {position} is not an object.")
            continue
        eid = entry.get("id")
        if type(eid) is not int or eid <= 0:
            errors.append(f"{label}: entry {position} has invalid integer ID {eid!r}.")
            continue
        if eid in index:
            errors.append(f"{label}: duplicate ID {eid}.")
            continue
        if entry.get("status", "active") not in ("active", "deprecated"):
            errors.append(f"{label}: ID {eid} has invalid status.")
        index[eid] = entry
    return index


def validate_history(base: Any, candidate: Any) -> tuple[list[str], list[str]]:
    """Compare exact snapshots; no mutation, replacement following or inference."""
    errors: list[str] = []
    warnings: list[str] = []
    before = _index(base, "trusted base", errors)
    after = _index(candidate, "candidate", errors)
    if errors:
        return errors, warnings
    missing = object()
    for eid, old in sorted(before.items()):
        if eid not in after:
            errors.append(f"Published ID {eid} removed; retain a tombstone instead.")
            continue
        new = after[eid]
        old_status = old.get("status", "active")
        new_status = new.get("status", "active")
        if old_status == "deprecated" and new_status != "deprecated":
            errors.append(f"Deprecated ID {eid} reactivated; tombstones are monotonic.")
        elif old_status != new_status:
            warnings.append(f"ID {eid} status changed; review deprecation and references.")
        fields = [
            field for field in _IDENTITY_FIELDS
            if old.get(field, missing) != new.get(field, missing)
        ]
        if fields:
            warnings.append(
                f"ID {eid} identity-sensitive fields changed ({', '.join(fields)}); "
                "review continuity; spelling changes may be legitimate."
            )
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        base = load_snapshot(args.base)
        candidate = load_snapshot(args.candidate)
    except (OSError, ValueError) as exc:
        print(f"ERROR: could not read history snapshots: {exc}")
        return 1
    errors, warnings = validate_history(base, candidate)
    for message in errors:
        print(f"ERROR: {message}")
    for message in warnings:
        print(f"REVIEW: {message}")
    if errors:
        return 1
    print(
        f"Published ID continuity check passed ({len(warnings)} review finding(s)); "
        "not proof of identity equivalence or pre-baseline history."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
