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


def comment_sources(conn, units, chars):
    """Resolve dialogue-only IDs. Never manufacture cards or costume names."""
    def columns(table):
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}

    owners = {}

    def link(uid, owner):
        if (str(uid) not in units and owner in chars and not chars[owner].get("members")
                and chars[owner].get("voice")):
            owners[str(uid)] = owner

    if {"id", "use_type", "voice_id"} <= columns("unit_comments"):
        blocks = defaultdict(list)
        for uid, key, use, voice in conn.execute(
                "SELECT unit_id,id,use_type,voice_id FROM unit_comments WHERE target_unit_id=0 ORDER BY id"):
            blocks[uid].append((key, use, voice))

        def matches(uid, slots):
            start = uid // 100 * 1000
            return blocks.get(uid) == [(start + slot, 2 if voice == 6 else 1, voice)
                                       for slot, voice in slots]

        primary = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (11, 6)]
        for uid in blocks:
            base = uid // 100 * 100 + 1
            if uid - base not in (30, 60) or not matches(base, primary):
                continue
            slots = ([(13 + i, i + 1) for i in range(5)] if uid == base + 60 else
                     [(6, 1), (7, 2), (8, 3), (9, 4), (10, 5), (12, 6)])
            # Reviewed homescreen.csv anomalies: Yuni omits slot 10,
            # Chieru (School Festival) swaps the recordings for slots 7/8.
            if uid == 111031:
                slots.remove((10, 5))
            elif uid == 116331:
                slots[1:3] = [(7, 3), (8, 2)]
            if matches(uid, slots):
                link(uid, units.get(str(base), {}).get("owner"))

    if {"id", "trigger", "voice_id", "time", "description"} <= columns("room_unit_comments"):
        room = defaultdict(dict)
        for uid, key, *row in conn.execute(
                "SELECT unit_id,id,trigger,voice_id,time,description FROM room_unit_comments"):
            room[uid][key] = row
        for uid, lines in room.items():
            # Alternate rooms repeat the 24 interaction slots 25 IDs later.
            # Require at least one identical script at its corresponding slot.
            if uid % 100 != 2 or len(lines) != 24:
                continue
            base = room.get(uid - 1, {})
            if not all(base.get(k - 25, [])[:3] == row[:3] for k, row in lines.items()):
                continue
            card = units.get(str(uid - 1), {})
            # BondStory_1057: Djeeta cannot reverse her job change.
            # Her martial artist form rewrites every line.
            changed_job = (uid == 105702 and card.get("jp") == "ジータ"
                           and lines.get(1978, [None])[-1] == r"ジョブチェンジ！\n…叫んでも\n戻らないよ")
            if changed_job or any(row[3] and base[k - 25] == row for k, row in lines.items()):
                link(uid, card.get("owner"))

        # BondStory_1328: Lyrael hosts the Christmas friendship party.
        # The final two furniture reactions have separate IDs in guildhouse.csv.
        if (room.get(132803) == {8709: [3, 14, 0, r"まぁ…！\nよくできていますね\nサプライズプレゼント\n…でしょうか。ふふ♪"]}
                and room.get(132804) == {8710: [3, 15, 0, r"ど、どうでしょう…？\n親善交流の催しに\nなりそうでしょうか…"]}
                and units.get("132801", {}).get("jp") == "ライラエル（クリスマス）"):
            for uid in (132803, 132804):
                link(uid, units["132801"]["owner"])

        # Guildhouse guests and furniture, not playable units. ConstText
        # 2011/2028, ExtraStory_4001 and room_item_detail 2501/2803.
        for uid, name, count, cue in (
                (190901, "ネビア", 18, "幻影湖の霧を吸った"),
                (192101, "なかよしＸ　Ｍｋ―Ⅱ", 1, "ちぇるーん☆"),
                (192501, "ピップル", 12, "ぴっぷるぴっぷる♪")):
            lines = room.get(uid, {})
            hits = [eid for eid, char in chars.items() if char["jp"] == name]
            if len(hits) == 1 and len(lines) == count and any(r[3].startswith(cue) for r in lines.values()):
                link(uid, hits[0])
    return owners


def resolve(db, root=ROOT):
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        return _resolve(conn, root)


def _resolve(conn, root):
    files = domains("characters", "units", "variants", root=root)
    refs, exceptions = unit_links(files["units"], files["characters"])
    chars = {r["id"]: r for r in files["characters"] if r.get("status", "active") == "active"}
    variants = {}
    for row in files["variants"]:
        if row.get("status", "active") == "active":
            for key in labels(row):
                if variants.setdefault(key, row["en"]) != row["en"]:
                    raise ValueError(f"Ambiguous suffix {key}")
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

    # These target IDs are absent from unit_data. The Little Lyrical script
    # identifies Mimi (1808004, 1808015) and Kyouka (1808011 addresses both
    # other members). Only use the reviewed card when the exact target is absent.
    alternate = {("180801", "120402"): ("120401", "ミミ"),
                 ("180801", "120602"): ("120601", "キョウカ")}
    members = defaultdict(dict)
    room_members = {}
    subcards = {target for _, target in targets}
    for group, target in sorted(targets):
        group_row = chars.get(refs.get(group), {})
        card, expected = alternate.get((group, target), (target, None))
        if target in rows:
            card = target
        if not group_row.get("members") or card not in rows or card in exceptions:
            continue
        base, suffix = parts(rows[card][0])
        if expected and base != expected:
            continue
        if suffix not in labels(group_row) and not (
                group == "180801" and suffix == "リトルリリカル"):
            continue
        matches = [eid for eid in group_row["members"] if base in labels(chars[eid])]
        if len(matches) != 1 or refs.get(card, matches[0]) != matches[0]:
            continue
        eid = matches[0]
        if eid in anchors and rows[card][1] and rows[card][1] == rows[anchors[eid]][1]:
            members[group][target] = eid
            subcards.add(card)
            # A room comment uses the member card itself, not the group ID.
            room_members[card] = eid

    # Alternate home-screen records can share a complete set of target cards.
    # Match only the whole confirmed group. Never manufacture a unit owner.
    target_sets = defaultdict(set)
    for group, target in targets:
        target_sets[group].add(target)
    for group, cards in target_sets.items():
        if group in rows or len(cards) < 2:
            continue
        matches = [mapping for uid, mapping in members.items()
                   if uid in refs and cards == target_sets[uid] == mapping.keys()
                   and set(mapping.values()) == set(chars[refs[uid]]["members"])]
        if len(matches) == 1:
            members[group] = matches[0].copy()

    def evidence(uid):
        _, kana, actor = rows[uid]
        if kana and actor and not re.fullmatch(r"[-?？ー…\s]+|不明|未定|unknown|n/a", actor, re.I):
            return kana, actor
        return None

    def identify(uid, base, suffix):
        if uid in refs:
            return refs[uid], "reference"
        if uid in room_members:
            return room_members[uid], "group member"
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
    sources = comment_sources(conn, result, chars)
    return {"comment_sources": sources,
            "unresolved_sources": sorted(dialogue - result.keys() - members.keys() - sources.keys()),
            "units": result, "comment_members": dict(members), "unknown_suffixes": dict(unknown),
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
