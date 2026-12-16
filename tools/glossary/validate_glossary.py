#!/usr/bin/env python3
"""Canonical validator for docs/glossary/glossary.json (schema_version: 3).

Uses only the Python standard library (and optionally jsonschema if installed)
to enforce:
1. Structural conformance against docs/glossary/glossary.schema.json.
2. Stable ID uniqueness, positive integer typing, and deprecation referential safety.
3. B-Lite canonical-vs-alias normalization (only canonical entries hold identity fields).
4. Inverted gender_status gate (unverified entries forbidden from mode='auto').
5. Active mode='auto' (jp, context) uniqueness across jp + aliases_jp.
6. Voice profile (including exclude_unit_ids) & unit_override referential integrity.
7. Strictly tool-agnostic JSON hygiene (no repository path/glob keys).
8. Optional coverage & FK validation against read-only master_cdb_derived.db.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GLOSSARY = REPO_ROOT / "docs" / "glossary" / "glossary.json"
DEFAULT_SCHEMA = REPO_ROOT / "docs" / "glossary" / "glossary.schema.json"

IDENTITY_FIELDS: Set[str] = {
    "gender",
    "pronoun",
    "number",
    "gender_status",
    "self_ref_style",
    "members",
    "db_ref",
    "voice_id",
}
ALLOWED_CATEGORIES: Set[str] = {"character", "nickname", "guild", "term", "variant"}
ALLOWED_STATUS: Set[str] = {"active", "deprecated"}
ALLOWED_SURFACE_ROLES: Set[str] = {"alias", "nickname"}
ALLOWED_GENDERS: Set[str] = {"F", "M", "U", "N"}
ALLOWED_PRONOUNS: Set[str] = {"she", "he", "they", "it"}
ALLOWED_NUMBERS: Set[str] = {"singular", "plural"}
ALLOWED_GENDER_STATUS: Set[str] = {"verified", "unverified"}
ALLOWED_SELF_REF: Set[str] = {"first_person", "third_person_name", "mixed"}
ALLOWED_MODES: Set[str] = {"auto", "context_gated", "scoped", "prompt_only"}
ALLOWED_CONTEXTS: Set[str] = {"all", "dialogue", "ui", "unit_name", "profile"}
ALLOWED_BOUNDARIES: Set[str] = {"katakana_word", "none"}
ALLOWED_ENFORCE: Set[str] = {"error", "warning", "advisory", "none"}
ALLOWED_TAGS: Set[str] = {"F", "M", "PL", "IT", "U"}
FORBIDDEN_TOOL_KEYS: Set[str] = {"files_glob", "file_glob", "repo_path", "repo_paths"}

ALLOWED_ENTRY_KEYS: Set[str] = {
    "id",
    "status",
    "replaced_by",
    "category",
    "subtype",
    "jp",
    "aliases_jp",
    "en",
    "plural_en",
    "entity_id",
    "surface_role",
    "gender",
    "pronoun",
    "number",
    "gender_status",
    "self_ref_style",
    "members",
    "db_ref",
    "voice_id",
    "mode",
    "contexts",
    "boundary_override",
    "allow_honorific_slot",
    "jp_exclude",
    "enforce",
    "avoid",
    "speaker_hint",
    "target_hint",
    "provenance",
    "notes",
}


def _scan_forbidden_keys(obj: Any, path: str, errors: List[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_TOOL_KEYS:
                errors.append(f"{path}.{k}: forbidden repo-specific key in tool-agnostic glossary")
            _scan_forbidden_keys(v, f"{path}.{k}", errors)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _scan_forbidden_keys(item, f"{path}[{i}]", errors)


def _validate_with_optional_jsonschema(
    data: Dict[str, Any], schema: Dict[str, Any], errors: List[str]
) -> None:
    try:
        import jsonschema  # type: ignore
    except ImportError:
        return
    validator = jsonschema.Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        loc = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"[jsonschema] {loc}: {err.message}")


def validate_glossary_data(
    data: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
) -> Tuple[List[str], List[str]]:
    """Validate glossary v3 data. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return ["Top-level glossary JSON must be an object."], warnings

    if schema is not None:
        _validate_with_optional_jsonschema(data, schema, errors)

    _scan_forbidden_keys(data, "$", errors)

    # Top-level structure
    required_top = {
        "schema_version",
        "meta",
        "entries",
        "unit_overrides",
        "honorifics",
        "character_voices",
        "guardrails",
    }
    allowed_top = required_top | {"$schema"}
    missing_top = required_top - set(data.keys())
    extra_top = set(data.keys()) - allowed_top
    if missing_top:
        errors.append(f"Missing required top-level keys: {sorted(missing_top)}")
    if extra_top:
        errors.append(f"Unexpected top-level keys: {sorted(extra_top)}")
    if data.get("schema_version") != 3:
        errors.append(f"Expected schema_version == 3, got {data.get('schema_version')!r}")

    # Meta & placeholder regex checks
    meta = data.get("meta", {})
    if isinstance(meta, dict):
        ph = meta.get("placeholder", {})
        if not isinstance(ph, dict):
            errors.append("meta.placeholder must be an object.")
        else:
            tags = ph.get("tags", [])
            if set(tags) != ALLOWED_TAGS or len(tags) != 5:
                errors.append(f"meta.placeholder.tags must be exact 5 animate tags {sorted(ALLOWED_TAGS)}, got {tags!r}")
            for rk in ("regex", "leak_regex"):
                pat = ph.get(rk)
                if not isinstance(pat, str) or not pat:
                    errors.append(f"meta.placeholder.{rk} must be a non-empty regex string.")
                else:
                    try:
                        re.compile(pat)
                    except re.error as exc:
                        errors.append(f"meta.placeholder.{rk} invalid regex: {exc}")

    # Entries indexing & B-Lite checks
    entries = data.get("entries", [])
    if not isinstance(entries, list) or not entries:
        errors.append("entries must be a non-empty list.")
        return errors, warnings

    by_id: Dict[int, Dict[str, Any]] = {}
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{idx}] must be an object.")
            continue
        extra_keys = set(entry.keys()) - ALLOWED_ENTRY_KEYS
        if extra_keys:
            errors.append(f"entries[{idx}] (id={entry.get('id')}): unexpected keys {sorted(extra_keys)}")

        eid = entry.get("id")
        if not isinstance(eid, int) or isinstance(eid, bool) or eid < 1:
            errors.append(f"entries[{idx}]: id must be a positive integer, got {eid!r}")
            continue
        if eid in by_id:
            errors.append(f"Duplicate entry id: {eid}")
            continue
        by_id[eid] = entry

        cat = entry.get("category")
        if cat not in ALLOWED_CATEGORIES:
            errors.append(f"Entry {eid}: invalid category {cat!r}")
        for req_s in ("jp", "en"):
            val = entry.get(req_s)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"Entry {eid}: '{req_s}' must be a non-empty string.")
        status = entry.get("status", "active")
        if status not in ALLOWED_STATUS:
            errors.append(f"Entry {eid}: invalid status {status!r}")
        mode = entry.get("mode", "prompt_only")
        if mode not in ALLOWED_MODES:
            errors.append(f"Entry {eid}: invalid mode {mode!r}")
        enforce = entry.get("enforce", "advisory")
        if enforce not in ALLOWED_ENFORCE:
            errors.append(f"Entry {eid}: invalid enforce {enforce!r}")
        contexts = entry.get("contexts", ["all"])
        if not isinstance(contexts, list) or not contexts or any(c not in ALLOWED_CONTEXTS for c in contexts):
            errors.append(f"Entry {eid}: invalid contexts {contexts!r}")
        if "boundary_override" in entry and entry["boundary_override"] not in ALLOWED_BOUNDARIES:
            errors.append(f"Entry {eid}: invalid boundary_override {entry['boundary_override']!r}")

        # Canonical vs non-canonical B-Lite split
        has_entity_id = "entity_id" in entry
        if has_entity_id:
            ref_id = entry["entity_id"]
            if not isinstance(ref_id, int) or isinstance(ref_id, bool) or ref_id == eid:
                errors.append(f"Entry {eid}: non-canonical entity_id must be a distinct integer ID, got {ref_id!r}")
            if entry.get("surface_role") not in ALLOWED_SURFACE_ROLES:
                errors.append(f"Entry {eid}: non-canonical entry must declare surface_role in {sorted(ALLOWED_SURFACE_ROLES)}")
            dup_id_fields = sorted(IDENTITY_FIELDS & set(entry.keys()))
            if dup_id_fields:
                errors.append(
                    f"Entry {eid}: non-canonical entry must NOT declare identity fields {dup_id_fields}"
                )
        else:
            if "surface_role" in entry:
                errors.append(f"Entry {eid}: canonical entry must not declare surface_role.")
            if entry.get("gender") not in ALLOWED_GENDERS:
                errors.append(f"Entry {eid}: canonical entry missing/invalid gender {entry.get('gender')!r}")
            if entry.get("pronoun") not in ALLOWED_PRONOUNS:
                errors.append(f"Entry {eid}: canonical entry missing/invalid pronoun {entry.get('pronoun')!r}")
            if entry.get("gender_status") not in ALLOWED_GENDER_STATUS:
                errors.append(f"Entry {eid}: canonical entry missing/invalid gender_status {entry.get('gender_status')!r}")
            if "number" in entry and entry["number"] not in ALLOWED_NUMBERS:
                errors.append(f"Entry {eid}: invalid number {entry['number']!r}")
            if "self_ref_style" in entry and entry["self_ref_style"] not in ALLOWED_SELF_REF:
                errors.append(f"Entry {eid}: invalid self_ref_style {entry['self_ref_style']!r}")

    # Pass 2: Cross-entry referential integrity, inverted gender_status gate,
    # active auto (jp, context) uniqueness, and deprecation safety
    voices = data.get("character_voices", [])
    voice_ids: Set[str] = set()
    voice_referenced_entities: Set[int] = set()
    if isinstance(voices, list):
        for vi, v in enumerate(voices):
            if not isinstance(v, dict):
                errors.append(f"character_voices[{vi}] must be an object.")
                continue
            vid = v.get("voice_id")
            if not isinstance(vid, str) or not vid:
                errors.append(f"character_voices[{vi}]: invalid voice_id {vid!r}")
            elif vid in voice_ids:
                errors.append(f"Duplicate voice_id in character_voices: {vid!r}")
            else:
                voice_ids.add(vid)
            veid = v.get("entity_id")
            if veid not in by_id or "entity_id" in by_id[veid]:
                errors.append(f"character_voices[{vi}] ({vid}): entity_id {veid!r} must reference a canonical entry.")
            else:
                voice_referenced_entities.add(veid)
            if "exclude_unit_ids" in v:
                ex_uids = v["exclude_unit_ids"]
                if not isinstance(ex_uids, list) or any(
                    not isinstance(u, int) or isinstance(u, bool) or u < 100000 for u in ex_uids
                ):
                    errors.append(f"character_voices[{vi}] ({vid}): exclude_unit_ids must be list of 6-digit ints.")

    unit_overrides = data.get("unit_overrides", {})
    override_referenced_ids: Set[int] = set()
    if isinstance(unit_overrides, dict):
        for uid_str, ov in unit_overrides.items():
            if not re.match(r"^\d{6}$", str(uid_str)):
                errors.append(f"unit_overrides key {uid_str!r} must be a 6-digit string.")
            if not isinstance(ov, dict):
                errors.append(f"unit_overrides[{uid_str!r}] must be an object.")
                continue
            for fk in ("entry_id", "variant_entry_id"):
                ref = ov.get(fk)
                if ref not in by_id:
                    errors.append(f"unit_overrides[{uid_str!r}].{fk}={ref!r} does not exist.")
                else:
                    override_referenced_ids.add(ref)

    active_ref_targets: Set[int] = set()
    # Map (jp_surface) -> list of (entry_id, contexts) for active mode='auto'
    auto_surface_contexts: Dict[str, List[Tuple[int, Set[str]]]] = {}

    for eid, entry in by_id.items():
        status = entry.get("status", "active")
        mode = entry.get("mode", "prompt_only")
        contexts = set(entry.get("contexts", ["all"]))

        # Resolve canonical target
        canon = entry
        if "entity_id" in entry:
            ref_id = entry["entity_id"]
            if ref_id not in by_id:
                errors.append(f"Entry {eid}: entity_id {ref_id} does not exist.")
                continue
            target = by_id[ref_id]
            if "entity_id" in target:
                errors.append(f"Entry {eid}: entity_id {ref_id} points to a non-canonical entry.")
            canon = target
            if status == "active":
                active_ref_targets.add(ref_id)

        if "members" in entry:
            for mid in entry["members"]:
                if mid not in by_id or "entity_id" in by_id[mid]:
                    errors.append(f"Entry {eid}: members contains invalid/non-canonical id {mid!r}")
                elif status == "active":
                    active_ref_targets.add(mid)

        if "voice_id" in entry and entry["voice_id"] not in voice_ids:
            errors.append(f"Entry {eid}: voice_id {entry['voice_id']!r} not found in character_voices.")

        if "replaced_by" in entry:
            if status != "deprecated":
                errors.append(f"Entry {eid}: replaced_by is only allowed when status == 'deprecated'.")
            elif entry["replaced_by"] not in by_id:
                errors.append(f"Entry {eid}: replaced_by {entry['replaced_by']!r} does not exist.")

        # Inverted gender_status CI gate: unverified forbidden from mode='auto'
        if status == "active" and mode == "auto":
            if canon.get("gender_status") != "verified":
                errors.append(
                    f"Entry {eid} ({entry.get('jp')}): mode='auto' forbidden when canonical "
                    f"entity {canon.get('id')} has gender_status={canon.get('gender_status')!r} != 'verified'."
                )
            for surf in [entry["jp"], *entry.get("aliases_jp", [])]:
                prev_list = auto_surface_contexts.setdefault(surf, [])
                for other_id, other_ctx in prev_list:
                    overlaps = ("all" in contexts) or ("all" in other_ctx) or bool(contexts & other_ctx)
                    if overlaps:
                        errors.append(
                            f"Duplicate active mode='auto' (jp, context) pair for {surf!r}: "
                            f"entries {other_id} and {eid}"
                        )
                prev_list.append((eid, contexts))

    # Deprecation referential safety
    for eid, entry in by_id.items():
        if entry.get("status", "active") == "deprecated":
            if eid in active_ref_targets:
                errors.append(f"Cannot deprecate canonical entry {eid}: still referenced by an active alias/nickname/members.")
            if eid in override_referenced_ids:
                errors.append(f"Cannot deprecate entry {eid}: still referenced by unit_overrides.")
            if eid in voice_referenced_entities:
                errors.append(f"Cannot deprecate entry {eid}: still referenced by character_voices.")

    # Honorifics check
    hon = data.get("honorifics", {})
    if isinstance(hon, dict):
        seen_slots: Set[str] = set()
        seen_suf_jp: Set[str] = set()
        for s_item in hon.get("suffixes", []):
            sl = s_item.get("slot")
            if sl in seen_slots:
                errors.append(f"Duplicate honorific slot: {sl!r}")
            seen_slots.add(sl)
            for sjp in s_item.get("jp", []):
                if sjp in seen_suf_jp:
                    errors.append(f"Duplicate honorific JP suffix: {sjp!r}")
                seen_suf_jp.add(sjp)

    # Guardrails regex check
    guardrails = data.get("guardrails", {})
    if isinstance(guardrails, dict):
        for pat_obj in guardrails.get("forbidden_rhs_patterns", []):
            try:
                re.compile(pat_obj["pattern"])
            except Exception as exc:
                errors.append(f"guardrails.forbidden_rhs_patterns[{pat_obj.get('id')}]: invalid regex: {exc}")

    # Optional master_cdb_derived.db coverage & FK check
    if db_path is not None:
        if not db_path.exists():
            errors.append(f"DB path not found: {db_path}")
        else:
            conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
            try:
                db_unit_ids = {
                    int(r[0]) for r in conn.execute("SELECT unit_id FROM unit_data")
                }
                profile_bases = {
                    re.sub(r"（.*）$", "", r[0])
                    for r in conn.execute("SELECT unit_name FROM unit_profile")
                }
            finally:
                conn.close()

            active_char_surfaces: Set[str] = set()
            for eid, entry in by_id.items():
                if entry.get("status", "active") != "active":
                    continue
                if entry.get("category") == "character":
                    active_char_surfaces.add(entry["jp"])
                    active_char_surfaces.update(entry.get("aliases_jp", []))
                db_ref = entry.get("db_ref")
                if isinstance(db_ref, dict):
                    buid = db_ref.get("base_unit_id")
                    if buid is not None and buid not in db_unit_ids:
                        errors.append(f"Entry {eid}: db_ref.base_unit_id {buid} not found in unit_data.")
                    for uid in db_ref.get("unit_ids", []):
                        if uid not in db_unit_ids:
                            errors.append(f"Entry {eid}: db_ref.unit_ids contains {uid} not found in unit_data.")

            missing_bases = sorted(profile_bases - active_char_surfaces)
            if missing_bases:
                errors.append(f"DB unit_profile base names missing from active glossary characters: {missing_bases}")

    return errors, warnings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate docs/glossary/glossary.json (v3).")
    parser.add_argument("--glossary", type=Path, default=DEFAULT_GLOSSARY, help="Path to glossary.json")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Path to glossary.schema.json")
    parser.add_argument("--db", type=Path, default=None, help="Optional path to read-only master_cdb_derived.db")
    args = parser.parse_args(argv)

    data = json.loads(args.glossary.read_text(encoding="utf-8"))
    schema = json.loads(args.schema.read_text(encoding="utf-8")) if args.schema.exists() else None
    errors, warnings = validate_glossary_data(data, schema=schema, db_path=args.db)

    for w in warnings:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}")

    if errors:
        print(f"Validation FAILED: {len(errors)} error(s), {len(warnings)} warning(s).")
        return 1

    print(
        f"Validation PASSED: {len(data.get('entries', []))} entries, "
        f"{len(data.get('character_voices', []))} voices, "
        f"{len(data.get('honorifics', {}).get('suffixes', []))} honorific slots"
        + (f", DB checked ({args.db.name})" if args.db else "")
        + "."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
