"""Resolve a read-only game DB. Run python -m tools.glossary.units --help."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

if __package__:
    from .catalog import ROOT, domains, read_json, unit_links
    from .unit_name_composer import normalize_jp_key as norm
else:
    from catalog import ROOT, domains, read_json, unit_links
    from unit_name_composer import normalize_jp_key as norm


def parts(name):
    match = re.fullmatch(r"([^()（）]+)(?:（([^()（）]+)）|\(([^()（）]+)\))?", norm(name))
    if not match:
        return None, None
    base, suffix = norm(match[1]), norm(match[2] or match[3] or "")
    if not base or (not suffix and (match[2] or match[3])):
        return None, None
    return base, suffix


def labels(row):
    return {norm(s) for s in (row["jp"], *row.get("aliases_jp", []))}


def resolve(db, root=ROOT):
    files = domains("characters", "units", "variants", root=root)
    refs, exceptions = unit_links(files["units"], files["characters"])
    chars = {r["id"]: r for r in files["characters"] if r.get("status", "active") == "active"}
    variants = {}
    for row in files["variants"]:
        if row.get("status", "active") == "active":
            for key in labels(row):
                if variants.setdefault(key, row["en"]) != row["en"]:
                    raise ValueError(f"Ambiguous suffix {key}")
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        rows = {str(uid): (name, (kana or "").strip(), (actor or "").strip())
                for uid, name, kana, actor in conn.execute("""
                    SELECT d.unit_id, d.unit_name, d.kana, p.voice
                    FROM unit_data d LEFT JOIN unit_profile p USING(unit_id)
                    ORDER BY d.unit_id""")}
        dialogue = set()
        for table in ("unit_comments", "room_unit_comments"):
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                dialogue.update(str(r[0]) for r in conn.execute(f"SELECT DISTINCT unit_id FROM {table}"))
        targets = set()
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='unit_comments'").fetchone():
            targets = {(str(group), str(target)) for group, target in conn.execute(
                "SELECT DISTINCT unit_id, target_unit_id FROM unit_comments WHERE target_unit_id > 0")}
    missing = (set(refs) | set(exceptions)) - rows.keys()
    if missing:
        raise ValueError(f"Missing reviewed units: {sorted(missing)}")
    candidates = defaultdict(set)
    spellings = defaultdict(set)
    for eid, row in chars.items():
        for key in labels(row):
            spellings[key].add(row["en"])
            if row.get("subtype") in {"avatar_name", "short_name"} and "entity_id" not in row and not row.get("members"):
                candidates[key].add(eid)
    groups = {key for row in chars.values() if row.get("members") for key in labels(row)}
    anchors = {}
    for uid, eid in refs.items():
        name = rows[uid][0]
        base, suffix = parts(name)
        forms = labels(chars[eid])
        if not base or (norm(name) not in forms and base not in forms):
            raise ValueError(f"Changed reference {uid}: {name}")
        anchors[eid] = uid
        if chars[eid].get("subtype") in {"avatar_name", "short_name"} and not chars[eid].get("members"):
            candidates[base].add(eid)

    # Member cards identify people only within a confirmed group comment.
    members = defaultdict(dict)
    subcards = {target for _, target in targets}
    for group, target in sorted(targets):
        group_row = chars.get(refs.get(group), {})
        if not group_row.get("members") or target not in rows or target in exceptions:
            continue
        base, suffix = parts(rows[target][0])
        if not suffix:
            continue
        matches = [eid for eid in group_row["members"] if base in labels(chars[eid])]
        if len(matches) == 1 and refs.get(target, matches[0]) == matches[0]:
            members[group][target] = matches[0]

    def evidence(uid):
        _, kana, actor = rows[uid]
        if kana and actor and not re.fullmatch(r"[-?？ー…\s]+|不明|未定|unknown|n/a", actor, re.I):
            return kana, actor
        return None

    def identify(uid, base, suffix):
        if uid in refs:
            return refs[uid], "reference"
        if not base or not suffix:
            return None, "no valid variant"
        if uid in subcards or suffix in groups or suffix == "リトルリリカル":
            return None, "possible group"
        if not evidence(uid):
            return None, "missing kana or actor"
        choices = candidates[base]
        if not choices or any(i not in anchors or not evidence(anchors[i]) for i in choices):
            return None, "missing reference evidence"
        hits = [i for i in choices if evidence(anchors[i]) == evidence(uid)]
        if len(hits) != 1:
            return None, "ambiguous" if hits else "kana or actor mismatch"
        return hits[0], "variant"

    result = {}
    unknown = defaultdict(list)
    for uid, (name, kana, actor) in rows.items():
        if uid in exceptions:
            item = exceptions[uid]
            result[uid] = dict(owner=item["owner"], display=item["display_en"], reason="exception")
            continue
        base, suffix = parts(name)
        owner, reason = identify(uid, base, suffix)
        display = next(iter(spellings[base])) if len(spellings[base]) == 1 else None
        if owner and norm(name) in labels(chars[owner]):
            display = chars[owner]["en"]
        elif suffix and suffix not in variants:
            unknown[suffix].append(uid)
            display = None
        elif suffix and display:
            display += f" ({variants[suffix]})"
        display_issue = None if display else ("unknown suffix" if suffix in unknown else "unknown or ambiguous base")
        result[uid] = dict(owner=owner, display=display, reason=reason, display_issue=display_issue,
                           reference=anchors.get(owner), jp=name, kana=kana, actor=actor)
    return {"units": result, "comment_members": dict(members), "unknown_suffixes": dict(unknown),
            "unresolved_dialogue": sorted(uid for uid in dialogue & result.keys()
                                          if result[uid]["owner"] is None and uid not in exceptions),
            "unresolved_targets": sorted([group, target] for group, target in targets
                                         if group in refs and chars[refs[group]].get("members")
                                         and target not in members.get(group, {})),
            "missing_guidance": sorted({r["owner"] for uid, r in result.items() if uid in dialogue and r["owner"]
                                        and not chars[r["owner"]].get("members")
                                        and not chars[r["owner"]].get("voice")})}


def changes(previous, current):
    before, after = previous["units"], current["units"]
    return {uid: {"before": before.get(uid), "after": after.get(uid)}
            for uid in sorted(before.keys() | after.keys()) if before.get(uid) != after.get(uid)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("--previous", type=Path, help="Earlier JSON snapshot to compare")
    parser.add_argument("--unit", type=int, help="Print a single unit")
    args = parser.parse_args()
    snapshot = resolve(args.db)
    if args.previous:
        snapshot["changes"] = changes(read_json(args.previous), snapshot)
    if args.unit:
        snapshot = snapshot["units"][str(args.unit)]
    print(json.dumps(snapshot, indent=2))
