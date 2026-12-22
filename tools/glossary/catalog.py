"""Canonical v4 domains. Only validation and existing rule engines need a joined view."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "docs" / "glossary"
DOMAINS = ("characters", "nicknames", "guilds", "locations", "terms", "variants")
FILES = (*DOMAINS, "units", "rules", "honorifics")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid(value):
    raise ValueError(f"invalid JSON constant {value}")


def read_json(path):
    if path.is_symlink():
        raise ValueError(f"symlink input: {path}")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique,
                      parse_constant=_invalid)


def domain(row):
    return "locations" if row.get("subtype") == "location" else row["category"] + "s"


def domains(*names, root=ROOT):
    root = Path(root)
    if root.is_symlink() or (root / "glossary.json").exists():
        raise ValueError("Expected a single native v4 glossary")
    manifest = read_json(root / "manifest.json")
    if (set(manifest) != {"schema_version", "files"} or
            type(manifest["schema_version"]) is not int or manifest["schema_version"] != 4):
        raise ValueError("Expected a v4 manifest")
    paths = manifest["files"]
    if set(paths) != set(FILES) or len(set(paths.values())) != len(FILES):
        raise ValueError("Missing or duplicate glossary domains")
    for name in paths.values():
        if not re.fullmatch(r"[a-z][a-z0-9_-]*\.json", name) or name == "manifest.json":
            raise ValueError(f"Invalid domain path: {name}")
    result = {}
    for key in names or FILES:
        value = read_json(root / paths[key])
        if key in DOMAINS:
            if not isinstance(value, list) or not value:
                raise ValueError(f"Expected nonempty {key} array")
            for row in value:
                if domain(row) != key or (key == "locations" and row["category"] != "term"):
                    raise ValueError(f"Misplaced {key} entry")
                if {"voice_id", "db_ref", "character_voices"} & row.keys():
                    raise ValueError(f"Legacy ownership in {key}")
                if "voice" in row:
                    voice = row["voice"]
                    if (key != "characters" or "entity_id" in row or "members" in row
                            or "key" not in voice or {"entity_id", "voice_id", "exclude_unit_ids"} & voice.keys()):
                        raise ValueError(f"Invalid voice ownership: {row['id']}")
        result[key] = value
    return result


def unit_links(units, characters):
    if set(units) != {"references", "exceptions"}:
        raise ValueError("Expected references and exceptions")
    owners = {row["id"] for row in characters if "entity_id" not in row
              and row.get("status", "active") == "active"}
    refs = units["references"]
    exceptions = units["exceptions"]
    if set(refs) & set(exceptions) or len(set(refs.values())) != len(refs):
        raise ValueError("Conflicting unit ownership")
    for uid in (*refs, *exceptions):
        if not re.fullmatch("[1-9][0-9]{5}", uid):
            raise ValueError(f"Invalid unit ID: {uid}")
        if uid in refs:
            target = refs[uid]
        else:
            row = exceptions[uid]
            target = row["entry_id"]
            if row["owner"] is not None and (type(row["owner"]) is not int or row["owner"] != target):
                raise ValueError(f"Conflicting exception owner: {uid}")
        if type(target) is not int or target not in owners:
            raise ValueError(f"Unknown unit target: {uid}")
    return refs, exceptions


def rule_view(path=ROOT):
    """Transient input for the established schema, history and placeholder predicates."""
    path = Path(path)
    if not path.is_dir() and path.name != "manifest.json":
        return read_json(path)
    root = path.parent if path.name == "manifest.json" else path
    if not (root / "manifest.json").exists():
        if path == root and (root / "glossary.json").is_file():
            return read_json(root / "glossary.json")
        raise ValueError("Missing manifest")
    files = domains(root=root)
    rules = files["rules"]
    if set(rules) != {"meta", "guardrails"}:
        raise ValueError("Invalid rules")
    entries = [row for name in DOMAINS for row in files[name]]
    chars = {row["id"]: row for row in files["characters"]}
    refs, exceptions = unit_links(files["units"], files["characters"])
    for uid, owner in refs.items():
        chars[owner]["db_ref"] = {"base_unit_id": int(uid)}
    for uid, row in exceptions.items():
        owner = row.pop("owner")
        if owner is not None:
            chars[owner].setdefault("db_ref", {}).setdefault("unit_ids", []).append(int(uid))
    voices = []
    for row in chars.values():
        if "voice" in row:
            voice = row.pop("voice")
            row["voice_id"] = voice.pop("key")
            voices.append(dict(voice, voice_id=row["voice_id"], entity_id=row["id"]))
    return dict(rules, schema_version=3, entries=entries, character_voices=voices,
                honorifics=files["honorifics"], unit_overrides={}, non_playable_units=exceptions)
