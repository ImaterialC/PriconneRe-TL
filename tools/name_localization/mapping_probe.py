# Trigger mapping and palette audit against the current branch head.
#!/usr/bin/env python3
"""Validate the 4-digit Name texture mapping against the actual SQLite master DB."""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sqlite3
import urllib.request
from urllib.parse import quote
from collections import Counter, defaultdict
from pathlib import Path

DB_URL = "https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/sample/master.db"
JP_API = "https://api.github.com/repos/ImaterialC/Misora-Reference/contents/Datamine/name?ref=main"
EN_TREE_API = "https://api.github.com/repos/ImaterialC/PriconneRe-TL/git/trees/master?recursive=1"
EN_PREFIX = "src/BepInEx/Translation/en/Other/Alpha/Name/"
DB_PATH = Path("/tmp/priconne_master.db")


def get_bytes(url: str) -> bytes:
    headers = {"User-Agent": "PriconneRe-TL-name-audit/1.0"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read()


def get_json(url: str):
    return json.loads(get_bytes(url).decode("utf-8"))


def classify_palette(data: bytes) -> tuple[str, int, int, int]:
    """Conservative palette classifier; reports counts, not a visual-quality verdict."""
    try:
        from PIL import Image
        from colorsys import rgb_to_hsv
        image = Image.open(io.BytesIO(data)).convert("RGBA")
        pink = 0
        gold = 0
        total = 0
        for red, green, blue, alpha in image.getdata():
            total += 1
            if alpha < 40:
                continue
            hue, saturation, value = rgb_to_hsv(red / 255, green / 255, blue / 255)
            if saturation < 0.22 or value < 0.20:
                continue
            deg = hue * 360
            if deg >= 320 or deg <= 12:
                pink += 1
            elif 18 <= deg <= 68:
                gold += 1
        if pink + gold < 10:
            label = "UNKNOWN"
        elif pink / (pink + gold) >= 0.65:
            label = "PINK"
        elif gold / (pink + gold) >= 0.65:
            label = "GOLDEN"
        else:
            label = "MIXED"
        return label, pink, gold, total
    except Exception:
        return "IMAGE_ERROR", 0, 0, 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="Name_Workbench")
    args = parser.parse_args()
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    db_bytes = get_bytes(DB_URL)
    DB_PATH.write_bytes(db_bytes)
    connection = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row

    tables = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    if "unit_data" not in tables or "unit_profile" not in tables:
        raise RuntimeError("Required tables unit_data / unit_profile are absent.")
    unit_columns = {row[1] for row in connection.execute("PRAGMA table_info(unit_data)")}
    needed = {"unit_id", "rarity", "unit_name", "unit_name_jp"}
    if not needed.issubset(unit_columns):
        raise RuntimeError(f"unit_data is missing required columns: {sorted(needed-unit_columns)}")
    profile_columns = {row[1] for row in connection.execute("PRAGMA table_info(unit_profile)")}
    if not {"unit_id", "unit_name", "unit_name_jp"}.issubset(profile_columns):
        raise RuntimeError("unit_profile schema does not expose the expected cross-reference columns.")

    unit_rows = connection.execute(
        "SELECT unit_id, rarity, unit_name, unit_name_jp, original_unit_id FROM unit_data"
    ).fetchall()
    profile_rows = connection.execute(
        "SELECT unit_id, unit_name, unit_name_jp FROM unit_profile"
    ).fetchall()
    by_texture = defaultdict(list)
    for row in unit_rows:
        by_texture[int(row["unit_id"]) // 100].append(row)
    profile_by_unit = {int(row["unit_id"]): row for row in profile_rows}

    jp_listing = get_json(JP_API)
    jp_files = sorted(
        item["name"] for item in jp_listing
        if item.get("type") == "file" and item["name"].lower().endswith(".png")
        and item["name"].startswith("chara_name_")
    )
    jp_ids = [int(name[len("chara_name_"):-4]) for name in jp_files]
    en_tree_json = get_json(EN_TREE_API)
    if en_tree_json.get("truncated"):
        raise RuntimeError("Target repository recursive tree was truncated.")
    en_entries = [
        item for item in en_tree_json["tree"]
        if item.get("type") == "blob" and item["path"].startswith(EN_PREFIX)
        and item["path"].lower().endswith(".png")
    ]
    en_by_id = defaultdict(list)
    for item in en_entries:
        filename = item["path"].rsplit("/", 1)[-1]
        if filename.startswith("chara_name_"):
            try:
                en_by_id[int(filename[len("chara_name_"):-4])].append(item["path"])
            except ValueError:
                continue

    style_by_path = {}
    for item in en_entries:
        raw_url = "https://raw.githubusercontent.com/ImaterialC/PriconneRe-TL/master/" + quote(item["path"], safe="/")
        try:
            style_by_path[item["path"]] = classify_palette(get_bytes(raw_url))
        except Exception:
            style_by_path[item["path"]] = ("DOWNLOAD_ERROR", 0, 0, 0)

    rows_out = []
    character_matrix = defaultdict(lambda: {
        "ids": set(), "pink_ids": set(), "golden_ids": set(),
        "en_pink": set(), "en_golden": set(), "en_unknown": set(),
        "ambiguous_ids": set(), "unmapped_ids": set()
    })
    status_counts = Counter()
    profile_mismatches = []

    for texture_id, filename in zip(jp_ids, jp_files):
        candidates = by_texture.get(texture_id, [])
        names = sorted({str(row["unit_name"] or "").strip() for row in candidates if row["unit_name"]})
        jp_names = sorted({str(row["unit_name_jp"] or "").strip() for row in candidates if row["unit_name_jp"]})
        rarities = sorted({int(row["rarity"]) for row in candidates if row["rarity"] is not None})
        unit_ids = sorted({int(row["unit_id"]) for row in candidates})
        original_ids = sorted({int(row["original_unit_id"]) for row in candidates if row["original_unit_id"]})
        profile_matches = []
        for candidate in candidates:
            prof = profile_by_unit.get(int(candidate["unit_id"]))
            if prof:
                if str(prof["unit_name"]) != str(candidate["unit_name"]) or str(prof["unit_name_jp"]) != str(candidate["unit_name_jp"]):
                    profile_mismatches.append({
                        "texture_id": texture_id, "unit_id": int(candidate["unit_id"]),
                        "unit_name": candidate["unit_name"], "profile_unit_name": prof["unit_name"],
                        "unit_name_jp": candidate["unit_name_jp"], "profile_unit_name_jp": prof["unit_name_jp"]
                    })
                profile_matches.append(int(candidate["unit_id"]))
        if len(names) == 1 and len(jp_names) == 1 and len(rarities) == 1 and candidates:
            mapping_status = "MAPPED"
            character = names[0]
            rarity = rarities[0]
            target_style = "GOLDEN" if rarity == 3 else ("PINK" if rarity in (1, 2) else "UNSUPPORTED_RARITY")
        elif not candidates:
            mapping_status = "NO_METADATA"
            character = ""
            rarity = None
            target_style = ""
        else:
            mapping_status = "AMBIGUOUS_METADATA"
            character = names[0] if len(names) == 1 else ""
            rarity = rarities[0] if len(rarities) == 1 else None
            target_style = ""
        status_counts[mapping_status] += 1
        matrix = character_matrix[character]
        matrix["ids"].add(texture_id)
        if target_style == "PINK":
            matrix["pink_ids"].add(texture_id)
        elif target_style == "GOLDEN":
            matrix["golden_ids"].add(texture_id)
        elif mapping_status == "NO_METADATA":
            matrix["unmapped_ids"].add(texture_id)
        else:
            matrix["ambiguous_ids"].add(texture_id)

        existing_paths = en_by_id.get(texture_id, [])
        existing_styles = sorted({style_by_path.get(path, ("UNKNOWN", 0, 0, 0))[0] for path in existing_paths})
        if mapping_status == "MAPPED":
            for path in existing_paths:
                style = style_by_path.get(path, ("UNKNOWN", 0, 0, 0))[0]
                if style == "PINK":
                    matrix["en_pink"].add(texture_id)
                elif style == "GOLDEN":
                    matrix["en_golden"].add(texture_id)
                else:
                    matrix["en_unknown"].add(texture_id)

        profile_status = "PROFILE_MATCHED" if mapping_status == "MAPPED" and len(profile_matches) == len(unit_ids) else ("PROFILE_MISSING_FOR_SOME_VARIANTS" if mapping_status == "MAPPED" else "NOT_CHECKED")
        rows_out.append({
            "unit_id": texture_id, "filename": filename, "character_name": character,
            "character_name_jp": jp_names[0] if len(jp_names) == 1 else " | ".join(jp_names),
            "rarity_values": ";".join(map(str, rarities)), "target_style": target_style,
            "variant_unit_ids": ";".join(map(str, unit_ids)), "variant_count": len(unit_ids),
            "original_unit_ids": ";".join(map(str, original_ids)),
            "mapping_status": mapping_status, "profile_status": profile_status,
            "existing_english_paths": " | ".join(existing_paths),
            "existing_english_styles": ";".join(existing_styles)
        })

    with (out / "mapping_candidates.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows_out[0].keys()))
        writer.writeheader()
        writer.writerows(rows_out)

    lines = [
        "# Unit ID Mapping Audit", "",
        f"- Database source: {DB_URL}",
        f"- Downloaded SQLite bytes: {len(db_bytes):,}",
        f"- unit_data rows inspected: {len(unit_rows):,}",
        f"- unit_profile rows inspected: {len(profile_rows):,}",
        f"- Japanese source PNGs: {len(jp_files):,}",
        f"- Existing English PNG paths in target Name tree: {len(en_entries):,}", "",
        "## Mapping Result", "",
        "| Status | Units |", "|---|---:|",
    ]
    for label in ("MAPPED", "NO_METADATA", "AMBIGUOUS_METADATA"):
        lines.append(f"| {label} | {status_counts[label]} |")
    lines.extend([
        "",
        "The candidate texture key tested is unit_data.unit_id // 100. A texture ID is accepted only when all matching rows agree on one English name, one Japanese name, and one starting rarity. Profile values are checked independently; mismatches are listed below.",
        "",
        "Style convention applied: starting rarity 1/2 = PINK; 3 = GOLDEN. Other rarity values are not silently mapped.",
        "",
        "## Existing English Palette Audit", "",
        "Hue-band counts include sufficiently saturated, non-transparent pixels. This is a first-pass classifier, not a complete visual-quality verdict.",
        "", "| Palette classification | Files |", "|---|---:|",
    ])
    palette_counts = Counter(value[0] for value in style_by_path.values())
    for label, count in sorted(palette_counts.items()):
        lines.append(f"| {label} | {count} |")
    lines.extend([
        "",
        "## Character Coverage Matrix", "",
        "| Character | JP Pink IDs | JP Golden IDs | Existing English Pink IDs | Existing English Golden IDs | Unknown EN style IDs |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for character, values in sorted(character_matrix.items()):
        if not character:
            continue
        lines.append(
            f"| {character} | {len(values['pink_ids'])} | {len(values['golden_ids'])} | "
            f"{len(values['en_pink'])} | {len(values['en_golden'])} | {len(values['en_unknown'])} |"
        )
    lines.extend(["", "## Profile Cross-Reference Mismatches", ""])
    if profile_mismatches:
        for item in profile_mismatches:
            lines.append(
                f"- Texture {item['texture_id']}, unit {item['unit_id']}: "
                f"unit_data={item['unit_name']} / {item['unit_name_jp']}; "
                f"unit_profile={item['profile_unit_name']} / {item['profile_unit_name_jp']}"
            )
    else:
        lines.append("None.")
    lines.extend(["", "## Per-Texture Mapping Exceptions", ""])
    exceptions = [r for r in rows_out if r["mapping_status"] != "MAPPED" or r["profile_status"] != "PROFILE_MATCHED" or r["target_style"] == "UNSUPPORTED_RARITY"]
    if exceptions:
        for row in exceptions:
            lines.append(
                f"- {row['filename']}: {row['mapping_status']}; "
                f"name={row['character_name'] or '(none)'}; "
                f"rarities={row['rarity_values'] or '(none)'}; "
                f"profile={row['profile_status']}; variants={row['variant_unit_ids'] or '(none)'}"
            )
    else:
        lines.append("None.")
    lines.extend([
        "",
        "## Exact-ID English Presence", "",
        f"- Japanese IDs with an English file of the exact same ID: {sum(1 for r in rows_out if r['existing_english_paths'])}",
        f"- Japanese IDs without an English file of the exact same ID: {sum(1 for r in rows_out if not r['existing_english_paths'])}",
        "- Exact-ID presence is not equivalent to a style/character validation pass.",
        "", "## Source Notes", "",
        "- Full per-unit detail is in mapping_candidates.csv.",
        "- No mappings are inferred from visual resemblance.",
        "- No recolors or translation replacements are produced by this probe.", ""
    ])
    (out / "mapping_audit.md").write_text("\n".join(lines), encoding="utf-8")
    connection.close()
    print(f"Wrote {len(rows_out)} mapping rows; statuses={dict(status_counts)}")
    print(f"Existing English palette counts={dict(palette_counts)}")


if __name__ == "__main__":
    main()
