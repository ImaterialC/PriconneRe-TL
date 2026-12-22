#!/usr/bin/env python3
"""Canonical tree validator using the published logical entry schema.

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

if __package__:
    from .catalog import rule_view
else:
    from catalog import rule_view

from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from unit_name_composer import UNIT_VARIANT_RE, UnitNameComposer, normalize_variant_jp
except ImportError:
    from tools.glossary.unit_name_composer import UNIT_VARIANT_RE, UnitNameComposer, normalize_variant_jp

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GLOSSARY = REPO_ROOT / "docs" / "glossary"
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
    data: Dict[str, Any],
    schema: Dict[str, Any],
    errors: List[str],
    warnings: List[str],
    *,
    require_schema: bool = False,
) -> None:
    try:
        import jsonschema  # type: ignore
    except ImportError:
        msg = "Python package 'jsonschema' is not installed; structural JSON Schema validation skipped."
        if require_schema:
            errors.append(f"[require-schema] {msg}")
        else:
            warnings.append(msg)
        return
    validator = jsonschema.Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        loc = ".".join(str(p) for p in err.path) or "<root>"
        errors.append(f"[jsonschema] {loc}: {err.message}")


# Fixed declaration semantics from CONTRACT.md sections 3, 5 and 6.
# Do not derive these constants from candidate glossary data.
_SUPPORTED_PLACEHOLDER = {
    "template": "[[G_{tag}_{id}]]",
    "slotted_template": "[[G_{tag}_{id}:{slot}]]",
    "regex": r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]",
    "leak_regex": r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])",
}
_SUPPORTED_RULE_ID = "TL_NOTE_LEAK"
_SUPPORTED_RULE_PATTERN = r"\bTL\s*Note\s*:"


def validate_supported_rule_declarations(data: Any) -> List[str]:
    """Check the fixed rule declarations only, without compiling candidate regex.

    This is one acceptance predicate, not a complete safe-external loader.
    Shape, duplicate keys, resource bounds, identity and runtime checks are
    separate obligations. Rule reason/protected-context prose is not policy.
    """
    if not isinstance(data, dict):
        return ["Supported rule declarations require a glossary object."]
    errors: List[str] = []
    meta = data.get("meta")
    ph = meta.get("placeholder") if isinstance(meta, dict) else None
    if not isinstance(ph, dict):
        errors.append("Unsupported meta.placeholder declaration.")
    else:
        for key, expected in _SUPPORTED_PLACEHOLDER.items():
            if ph.get(key) != expected:
                errors.append(f"Unsupported meta.placeholder.{key} declaration.")
        tags = ph.get("tags")
        if (
            not isinstance(tags, list)
            or len(tags) != len(ALLOWED_TAGS)
            or any(not isinstance(tag, str) for tag in tags)
            or set(tags) != ALLOWED_TAGS
        ):
            errors.append("Unsupported meta.placeholder.tags declaration.")

    guardrails = data.get("guardrails")
    rules = guardrails.get("forbidden_rhs_patterns") if isinstance(guardrails, dict) else None
    if (
        not isinstance(rules, list)
        or len(rules) != 1
        or not isinstance(rules[0], dict)
        or rules[0].get("id") != _SUPPORTED_RULE_ID
        or rules[0].get("pattern") != _SUPPORTED_RULE_PATTERN
    ):
        errors.append("Unsupported guardrails.forbidden_rhs_patterns: expected exactly the fixed TL_NOTE_LEAK rule.")
    return errors


def validate_candidate_conflicts(data: Any) -> List[str]:
    """Conservative safe-profile equal-priority collision predicate.

    Run on structurally validated entries. Identical literal surfaces with
    distinct source IDs, equal nickname priority and overlapping contexts can
    be simultaneous regardless of gating, boundary or exclusion policy.
    Different-length and nickname-vs-character precedence remain intentional.
    """
    errors: List[str] = []
    seen: Dict[Tuple[str, bool], List[Tuple[int, Set[str]]]] = {}
    for entry in data["entries"]:
        if entry.get("status", "active") != "active":
            continue
        if entry["category"] not in ("character", "nickname"):
            continue
        if entry.get("mode", "prompt_only") not in ("auto", "context_gated"):
            continue
        eid = entry["id"]
        contexts = set(entry.get("contexts", ["all"]))
        for surface in dict.fromkeys([entry["jp"], *entry.get("aliases_jp", [])]):
            key = (surface, entry["category"] == "nickname")
            previous = seen.setdefault(key, [])
            for other_id, other_contexts in previous:
                if eid != other_id and (
                    "all" in contexts or "all" in other_contexts or contexts & other_contexts
                ):
                    errors.append(
                        f"Conflicting equal-priority candidates {other_id} and {eid} for {surface!r}."
                    )
            previous.append((eid, contexts))
    return errors


def _is_entry_id(value: Any) -> bool:
    return type(value) is int and value > 0


def validate_replacement_chains(by_id: Dict[int, Dict[str, Any]]) -> List[str]:
    """Validate explicit successor chains, without rewriting any references."""
    errors: List[str] = []
    resolved: Dict[int, Optional[str]] = {}
    for eid, entry in by_id.items():
        if "replaced_by" not in entry:
            continue
        if entry.get("status", "active") != "deprecated":
            errors.append(f"Entry {eid}: replaced_by is only allowed when status == 'deprecated'.")
            continue
        path: Set[int] = set()
        current = eid
        reason: Optional[str] = None
        while True:
            if current in resolved:
                reason = resolved[current]
                break
            if current in path:
                reason = "replacement cycle"
                break
            path.add(current)
            node = by_id[current]
            if node.get("status", "active") == "active":
                if "replaced_by" in node:
                    reason = "active terminal declares replaced_by"
                break
            if "replaced_by" not in node:
                reason = "replacement chain ends at non-active entry"
                break
            successor = node["replaced_by"]
            if not _is_entry_id(successor) or successor not in by_id:
                reason = "invalid or missing replaced_by target"
                break
            current = successor
        for visited in path:
            resolved[visited] = reason
        if reason is not None:
            errors.append(f"Entry {eid}: {reason}.")
    return errors


def validate_display_conflicts(data: Dict[str, Any]) -> List[str]:
    """Check normalized composer keys; do not change reference composition."""
    errors: List[str] = []
    seen: Dict[Tuple[str, str], Tuple[int, str]] = {}
    for entry in data["entries"]:
        if entry.get("status", "active") != "active" or entry["category"] not in ("character", "variant"):
            continue
        for surface in [entry["jp"], *entry.get("aliases_jp", [])]:
            key = (entry["category"], normalize_variant_jp(surface))
            previous = seen.setdefault(key, (entry["id"], entry["en"]))
            if previous[1] != entry["en"]:
                errors.append(
                    f"Conflicting normalized display values for {key!r}: entries {previous[0]} and {entry['id']}."
                )
    return errors


def validate_voice_wording(data: Dict[str, Any], warnings: List[str]) -> List[str]:
    """Check voice mirrors against active lexical entries, never the reverse."""
    errors: List[str] = []
    by_surface: Dict[str, List[Dict[str, Any]]] = {}
    named: Dict[str, List[Dict[str, Any]]] = {}
    names: Dict[int, str] = {}
    avoid: List[Tuple[int, re.Pattern]] = []
    for entry in data["entries"]:
        if entry.get("status", "active") != "active":
            continue
        category = entry["category"]
        if category == "character" and "entity_id" not in entry:
            names[entry["id"]] = entry["en"]
        if category in ("guild", "term", "nickname"):
            for word in entry.get("avoid", []) or []:
                if not isinstance(word, str) or not word:
                    continue
                flags = 0 if category == "nickname" else re.I
                pattern = re.compile(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", flags)
                avoid.append((entry["id"], pattern))
        if category != "nickname":
            continue
        aliases = entry.get("aliases_jp", [])
        if not isinstance(aliases, list) or not all(isinstance(x, str) for x in aliases):
            errors.append(f"Entry {entry['id']}: expected a list of JP aliases.")
            continue
        for jp in [entry["jp"], *aliases]:
            by_surface.setdefault(jp, []).append(entry)
        # Only explicit speaker names for protagonist addresses. Hints do
        # not authorize matching, and "others" never becomes a speaker.
        if entry.get("subtype") in ("protagonist_nickname", "kinship") and entry.get("entity_id") == 1026:
            hint = entry.get("speaker_hint", "")
            if not isinstance(hint, str):
                errors.append(f"Entry {entry['id']}: expected a speaker_hint string.")
                continue
            hint = re.sub(r"\s*\([^)]*\)", "", hint)
            for speaker in re.split(r",\s*| / | and ", hint):
                if speaker and speaker != "others":
                    named.setdefault(speaker, []).append(entry)

    # A shorter and longer JP address can belong to different speakers.
    # Check quoted examples separately because they can mention third parties.
    addresses = {e["id"]: e for group in named.values() for e in group}
    for voice in data["character_voices"]:
        vid = voice["voice_id"]
        calls = voice.get("calls_yuuki", "")
        guidance = voice.get("tl_guidance", "")
        if not isinstance(calls, str) or not isinstance(guidance, str):
            errors.append(f"{vid}: calls_yuuki and tl_guidance must be strings.")
            continue
        # Compare entire surfaces, e.g. ヒーロー versus ヒーローさん.
        matched: Set[int] = set()
        for part in calls.split(" / "):
            pair = re.fullmatch(r"(.+?) \(([^()]+)\)", part)
            if not pair:
                continue
            en, jp = pair.groups()
            choices = by_surface.get(jp, [])
            if choices and not any(e["en"] == en for e in choices):
                expected = ", ".join(f"{e['id']} {e['en']}" for e in choices)
                errors.append(f"{vid}: calls_yuuki {part!r} conflicts with nickname {expected}.")
            matched.update(e["id"] for e in choices if e["en"] == en)
        for entry in named.get(names.get(voice["entity_id"], ""), []):
            if entry["id"] not in matched:
                errors.append(
                    f"{vid}: calls_yuuki must mirror nickname {entry['id']} "
                    f"as {entry['en']} ({entry['jp']}) or an approved JP alias."
                )
        # Names like Yuuki and Naana are valid even when listed as
        # another character's avoid spelling. Do not ban them globally.
        examples = "\n".join(re.findall("“([^”]*)”", guidance))
        for eid in matched & addresses.keys():
            jp = addresses[eid]["jp"]
            for other, candidate in addresses.items():
                if other in matched or candidate["en"] == addresses[eid]["en"]:
                    continue
                if jp.startswith(candidate["jp"]) or candidate["jp"].startswith(jp):
                    token = re.escape(candidate["en"])
                    if re.search(rf"(?<![\w-]){token}(?![\w-])", examples):
                        warnings.append(f"{vid}: example uses nickname {other}, check against {eid}.")
        for eid, pattern in avoid:
            hit = pattern.search(examples)
            if hit:
                warnings.append(f"{vid}: dialogue example uses {hit.group()!r} discouraged by entry {eid}.")
    return errors


def validate_glossary_data(
    data: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
    db_path: Optional[Path] = None,
    *,
    require_schema: bool = False,
    require_supported_rules: bool = False,
    require_unambiguous_candidates: bool = False,
    require_unambiguous_display: bool = False,
) -> Tuple[List[str], List[str]]:
    """Validate glossary v3 data. Returns (errors, warnings).

    Opt-in fixed rule and conflict gates are not full safe-external acceptance.
    Default trusted validation also enforces snapshot lifecycle and reference integrity.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not isinstance(data, dict):
        return ["Top-level glossary JSON must be an object."], warnings

    supported_checks = require_supported_rules or require_unambiguous_candidates or require_unambiguous_display
    if supported_checks:
        require_schema = True
        if type(data.get("schema_version")) is not int:
            return ["Expected integer schema_version == 3."], warnings

    if require_supported_rules:
        errors.extend(validate_supported_rule_declarations(data))
        if errors:
            return errors, warnings

    if schema is not None:
        _validate_with_optional_jsonschema(
            data, schema, errors, warnings, require_schema=require_schema
        )
    else:
        msg = "JSON schema was not provided or file is missing; structural JSON Schema validation skipped."
        if require_schema:
            errors.append(f"[require-schema] {msg}")
        else:
            warnings.append(msg)

    # Optional predicates assume a structurally valid document. Do not
    # proceed into legacy indexing when shape validation has failed.
    if supported_checks and errors:
        return errors, warnings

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
    allowed_top = required_top | {"$schema", "non_playable_units"}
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
                elif not require_supported_rules:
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
        if mode == "scoped" and cat != "variant":
            errors.append(
                f"Entry {eid}: mode='scoped' is only valid on category='variant' entries (got {cat!r})."
            )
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
            requires_identity = cat == "character" or (
                cat == "nickname" and mode in ("auto", "context_gated")
            )
            if requires_identity or "gender" in entry:
                if entry.get("gender") not in ALLOWED_GENDERS:
                    errors.append(f"Entry {eid}: canonical entry missing/invalid gender {entry.get('gender')!r}")
            if requires_identity or "pronoun" in entry:
                if entry.get("pronoun") not in ALLOWED_PRONOUNS:
                    errors.append(f"Entry {eid}: canonical entry missing/invalid pronoun {entry.get('pronoun')!r}")
            if requires_identity or "gender_status" in entry:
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
    voice_targets: Dict[str, int] = {}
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
            if not _is_entry_id(veid) or veid not in by_id or "entity_id" in by_id[veid]:
                errors.append(f"character_voices[{vi}] ({vid}): entity_id {veid!r} must reference a canonical entry.")
            else:
                voice_referenced_entities.add(veid)
                if isinstance(vid, str):
                    voice_targets[vid] = veid
                    if by_id[veid].get("voice_id") != vid:
                        errors.append(f"character_voices[{vi}] ({vid}): voice reciprocity mismatch for entity {veid}.")
            if "exclude_unit_ids" in v:
                ex_uids = v["exclude_unit_ids"]
                if not isinstance(ex_uids, list) or any(
                    type(u) is not int or not 100000 <= u <= 999999 for u in ex_uids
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
            char_entry: Optional[Dict[str, Any]] = None
            var_entry: Optional[Dict[str, Any]] = None
            ref_char = ov.get("entry_id")
            if not _is_entry_id(ref_char) or ref_char not in by_id:
                errors.append(f"unit_overrides[{uid_str!r}].entry_id={ref_char!r} does not exist.")
            else:
                override_referenced_ids.add(ref_char)
                char_entry = by_id[ref_char]
                if "entity_id" in char_entry or char_entry.get("category") != "character":
                    errors.append(
                        f"unit_overrides[{uid_str!r}].entry_id={ref_char!r} must reference a canonical 'character' entry."
                    )
            if "variant_entry_id" in ov:
                ref_var = ov["variant_entry_id"]
                if not _is_entry_id(ref_var) or ref_var not in by_id:
                    errors.append(f"unit_overrides[{uid_str!r}].variant_entry_id={ref_var!r} does not exist.")
                else:
                    override_referenced_ids.add(ref_var)
                    var_entry = by_id[ref_var]
                    if "entity_id" in var_entry or var_entry.get("category") != "variant":
                        errors.append(
                            f"unit_overrides[{uid_str!r}].variant_entry_id={ref_var!r} must reference a canonical 'variant' entry."
                        )
            disp_en = ov.get("display_en")
            if not isinstance(disp_en, str) or not disp_en.strip():
                errors.append(f"unit_overrides[{uid_str!r}].display_en must be a non-empty string.")
            if char_entry is not None and "base_en" in ov and ov["base_en"] != char_entry["en"]:
                errors.append(
                    f"unit_overrides[{uid_str!r}].base_en={ov['base_en']!r} != canonical character en={char_entry['en']!r}."
                )
            if var_entry is not None and "variant_en" in ov and ov["variant_en"] != var_entry["en"]:
                errors.append(
                    f"unit_overrides[{uid_str!r}].variant_en={ov['variant_en']!r} != canonical variant en={var_entry['en']!r}."
                )

    non_playable_units = data.get("non_playable_units")
    non_playable_referenced_ids: Set[int] = set()
    if non_playable_units is not None:
        if not isinstance(non_playable_units, dict):
            errors.append("non_playable_units must be an object.")
        else:
            allowed_npu_keys = {"display_en", "entry_id", "notes"}
            for uid_str, val in non_playable_units.items():
                if not re.match(r"^\d{6}$", str(uid_str)):
                    errors.append(f"non_playable_units key {uid_str!r} must be a 6-digit string.")
                if not isinstance(val, dict):
                    errors.append(
                        f"non_playable_units[{uid_str!r}] must be an object {{display_en, entry_id?, notes?}}."
                    )
                    continue
                extra_npu = set(val.keys()) - allowed_npu_keys
                if extra_npu:
                    errors.append(f"non_playable_units[{uid_str!r}]: unexpected keys {sorted(extra_npu)}")
                disp = val.get("display_en")
                if not isinstance(disp, str) or not disp.strip():
                    errors.append(f"non_playable_units[{uid_str!r}].display_en must be a non-empty string.")
                if "entry_id" in val:
                    ref_eid = val["entry_id"]
                    if not _is_entry_id(ref_eid) or ref_eid not in by_id or "entity_id" in by_id[ref_eid]:
                        errors.append(
                            f"non_playable_units[{uid_str!r}].entry_id={ref_eid!r} must reference a canonical entry."
                        )
                    else:
                        non_playable_referenced_ids.add(ref_eid)
                if "notes" in val and not isinstance(val["notes"], str):
                    errors.append(f"non_playable_units[{uid_str!r}].notes must be a string.")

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
            if not _is_entry_id(ref_id) or ref_id not in by_id:
                errors.append(f"Entry {eid}: entity_id {ref_id!r} is not an existing integer ID.")
                continue
            target = by_id[ref_id]
            if "entity_id" in target:
                errors.append(f"Entry {eid}: entity_id {ref_id} points to a non-canonical entry.")
            canon = target
            if status == "active":
                active_ref_targets.add(ref_id)

        if "members" in entry:
            if not isinstance(entry["members"], list):
                errors.append(f"Entry {eid}: members must be a list of integer IDs.")
            else:
                if len({mid for mid in entry["members"] if _is_entry_id(mid)}) != len(entry["members"]):
                    errors.append(f"Entry {eid}: duplicate or invalid group members")
                for mid in entry["members"]:
                    if not _is_entry_id(mid) or mid not in by_id or (
                        "entity_id" in by_id[mid] or "members" in by_id[mid]
                        or by_id[mid]["category"] != "character"
                    ):
                        errors.append(f"Entry {eid}: members contains invalid/non-canonical id {mid!r}")
                    elif status == "active":
                        active_ref_targets.add(mid)

        if "voice_id" in entry:
            vid = entry["voice_id"]
            if not isinstance(vid, str) or vid not in voice_ids:
                errors.append(f"Entry {eid}: voice_id {vid!r} not found in character_voices.")
            elif voice_targets.get(vid) != eid:
                errors.append(f"Entry {eid}: voice reciprocity mismatch for {vid!r}.")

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

    errors.extend(validate_replacement_chains(by_id))

    # Deprecation referential safety
    for eid, entry in by_id.items():
        if entry.get("status", "active") == "deprecated":
            if eid in active_ref_targets:
                errors.append(f"Cannot deprecate canonical entry {eid}: still referenced by an active alias/nickname/members.")
            if eid in override_referenced_ids:
                errors.append(f"Cannot deprecate entry {eid}: still referenced by unit_overrides.")
            if eid in non_playable_referenced_ids:
                errors.append(f"Cannot deprecate entry {eid}: still referenced by non_playable_units.")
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

    # Trusted legacy guardrails regex check. The opt-in gate already checked
    # exact fixed declarations; never compile patterns supplied by that data.
    guardrails = data.get("guardrails", {})
    if not require_supported_rules and isinstance(guardrails, dict):
        for pat_obj in guardrails.get("forbidden_rhs_patterns", []):
            try:
                re.compile(pat_obj["pattern"])
            except Exception as exc:
                errors.append(f"guardrails.forbidden_rhs_patterns[{pat_obj.get('id')}]: invalid regex: {exc}")

    if not errors:
        errors.extend(validate_voice_wording(data, warnings))

    # This check is opt-in; frozen trusted validation retains its legacy
    # auto-only uniqueness rule and accepts the gated-conflict fixture.
    if not errors:
        if require_unambiguous_candidates:
            errors.extend(validate_candidate_conflicts(data))
        if require_unambiguous_display:
            errors.extend(validate_display_conflicts(data))

    # Optional master_cdb_derived.db coverage & FK check
    if db_path is not None:
        if not db_path.exists():
            errors.append(f"DB path not found: {db_path}")
        else:
            conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                ud_cols = {
                    str(r[1]) for r in conn.execute("PRAGMA table_info(unit_data)")
                }
                up_cols = {
                    str(r[1]) for r in conn.execute("PRAGMA table_info(unit_profile)")
                }
                if "unit_name" in ud_cols:
                    ud_rows = [
                        (int(r[0]), str(r[1] or ""))
                        for r in conn.execute("SELECT unit_id, unit_name FROM unit_data")
                    ]
                    db_unit_ids = {uid for uid, _ in ud_rows}
                else:
                    ud_rows = []
                    db_unit_ids = {
                        int(r[0]) for r in conn.execute("SELECT unit_id FROM unit_data")
                    }

                profile_rows = [
                    (int(r[0]), str(r[1] or ""))
                    for r in conn.execute("SELECT unit_id, unit_name FROM unit_profile")
                ]
                profile_bases = {
                    normalize_variant_jp(re.sub(r"[（(].*[）)]$", "", uname.strip()))
                    for _, uname in profile_rows
                    if uname.strip()
                }
                db_guilds: Set[str] = set()
                if "guild" in up_cols:
                    for (g_raw,) in conn.execute(
                        "SELECT DISTINCT guild FROM unit_profile WHERE guild IS NOT NULL AND guild != ''"
                    ):
                        g_str = str(g_raw).strip()
                        if g_str and g_str not in ("-", "？？？"):
                            db_guilds.add(g_str)
            finally:
                conn.close()

            active_char_surfaces: Set[str] = set()
            active_variant_surfaces: Set[str] = set()
            active_guild_surfaces: Set[str] = set()
            for eid, entry in by_id.items():
                if entry.get("status", "active") != "active":
                    continue
                cat = entry.get("category")
                surfaces = [entry["jp"], *entry.get("aliases_jp", [])]
                if cat == "character":
                    active_char_surfaces.update(normalize_variant_jp(s) for s in surfaces)
                elif cat == "variant":
                    active_variant_surfaces.update(normalize_variant_jp(s) for s in surfaces)
                elif cat == "guild":
                    active_guild_surfaces.update(surfaces)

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

            # Verify all DB variant suffixes map to active variant entries
            db_variants: Set[str] = set()
            for _, uname in [*profile_rows, *ud_rows]:
                m = UNIT_VARIANT_RE.match(uname.strip())
                if m:
                    db_variants.add(normalize_variant_jp(m.group(2).strip()))
            missing_variants = sorted(db_variants - active_variant_surfaces)
            if missing_variants:
                warnings.append(
                    f"DB unit variant suffixes missing from active glossary variants: {missing_variants}"
                )

            # Verify all unit_profile guilds map to active guild entries
            missing_guilds = sorted(db_guilds - active_guild_surfaces)
            if missing_guilds:
                errors.append(
                    f"DB unit_profile guilds missing from active glossary guilds: {missing_guilds}"
                )

            # Verify every unit_profile.unit_name composes cleanly via UnitNameComposer
            try:
                composer = UnitNameComposer(data)
            except ValueError as exc:
                errors.append(f"UnitNameComposer initialization failed: {exc}")
            else:
                for uid, uname in profile_rows:
                    try:
                        composed = composer.compose(uname, unit_id=uid)
                    except KeyError as exc:
                        if str(exc.args[0]).startswith("Unknown variant tag"):
                            continue
                        errors.append(f"DB unit_profile {uid} ({uname!r}) failed composition: {exc}")
                    else:
                        if not composed.strip():
                            errors.append(f"DB unit_profile {uid} ({uname!r}) composed to empty string.")

            # Verify unit_overrides & non_playable_units 6-digit IDs exist in DB unit_data
            if isinstance(unit_overrides, dict):
                for uid_str in unit_overrides:
                    if re.match(r"^\d{6}$", str(uid_str)) and int(uid_str) not in db_unit_ids:
                        errors.append(
                            f"unit_overrides[{uid_str!r}] unit_id not found in DB unit_data."
                        )
            if isinstance(non_playable_units, dict):
                for uid_str in non_playable_units:
                    if re.match(r"^\d{6}$", str(uid_str)) and int(uid_str) not in db_unit_ids:
                        errors.append(
                            f"non_playable_units[{uid_str!r}] unit_id not found in DB unit_data."
                        )

    return errors, warnings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a glossary tree.")
    parser.add_argument("--glossary", type=Path, default=DEFAULT_GLOSSARY, help="Path to a glossary tree")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="Path to glossary.schema.json")
    parser.add_argument(
        "--require-schema",
        action="store_true",
        help="Fail closed if jsonschema is unavailable or --schema file is missing.",
    )
    parser.add_argument(
        "--require-supported-data-checks",
        action="store_true",
        help="Require fixed declarations and unambiguous candidate/display checks for repository data; not a complete external loader.",
    )
    parser.add_argument("--db", type=Path, default=None, help="Optional path to read-only master_cdb_derived.db")
    args = parser.parse_args(argv)

    if args.require_supported_data_checks:
        try:
            from validate_glossary_history import load_snapshot
        except ImportError:
            from tools.glossary.validate_glossary_history import load_snapshot
        try:
            data = load_snapshot(args.glossary)
            schema = load_snapshot(args.schema)
        except (OSError, ValueError) as exc:
            print(f"[ERROR] Cannot read supported-data inputs: {exc}")
            return 1
    else:
        data = rule_view(args.glossary)
        schema = json.loads(args.schema.read_text(encoding="utf-8")) if args.schema.exists() else None

    errors, warnings = validate_glossary_data(
        data,
        schema=schema,
        db_path=args.db,
        require_schema=args.require_schema,
        require_supported_rules=args.require_supported_data_checks,
        require_unambiguous_candidates=args.require_supported_data_checks,
        require_unambiguous_display=args.require_supported_data_checks,
    )

    root = args.glossary.parent if args.glossary.is_file() else args.glossary
    if args.db and (root / "manifest.json").exists() and not errors:
        if __package__:
            from .units import resolve
        else:
            from units import resolve
        try:
            snapshot = resolve(args.db, root)
            for uid in snapshot["unresolved_sources"]:
                warnings.append(f"Unconfirmed dialogue source {uid}")
            for uid in snapshot["unresolved_dialogue"]:
                warnings.append(f"Dialogue unit {uid}: {snapshot['units'][uid]['reason']}")
            for group, target in snapshot["unresolved_targets"]:
                warnings.append(f"Unconfirmed member {target} for group {group}")
            for eid in snapshot["missing_guidance"]:
                warnings.append(f"Character {eid}: missing guidance")
        except (ValueError, sqlite3.Error) as exc:
            errors.append(str(exc))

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
