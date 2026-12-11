#!/usr/bin/env python3
"""Build the Priconne Name localization workbench and safe first-pass outputs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from colorsys import rgb_to_hsv, hsv_to_rgb
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFont

DB_URL = "https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/sample/master.db"
JP_API = "https://api.github.com/repos/ImaterialC/Misora-Reference/contents/Datamine/name?ref=main"
EN_TREE_API = "https://api.github.com/repos/ImaterialC/PriconneRe-TL/git/trees/master?recursive=1"
JP_RAW = "https://raw.githubusercontent.com/ImaterialC/Misora-Reference/main/"
EN_RAW = "https://raw.githubusercontent.com/ImaterialC/PriconneRe-TL/master/"
EN_PREFIX = "src/BepInEx/Translation/en/Other/Alpha/Name/"
TARGET_PREFIX = "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/"
DB_PATH = Path("/tmp/priconne_master.db")


def get_bytes(url: str, timeout: int = 180) -> bytes:
    headers = {"User-Agent": "PriconneRe-TL-name-localization/1.0"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Download failed after retries: {url}: {last_error}")


def get_json(url: str):
    return json.loads(get_bytes(url).decode("utf-8"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_folder(name: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return value or "Unresolved_Character"


def canonical_name(name: str) -> str:
    """Collapse a trailing costume/collaboration qualifier to the displayed character name."""
    value = (name or "").strip()
    value = re.sub(r"\s+\([^()]*\)$", "", value).strip()
    return value or "Unresolved_Character"


def inspect_palette(image: Image.Image) -> str:
    pink = 0
    gold = 0
    for red, green, blue, alpha in image.convert("RGBA").getdata():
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
        return "UNKNOWN"
    if pink / (pink + gold) >= 0.65:
        return "PINK"
    if gold / (pink + gold) >= 0.65:
        return "GOLDEN"
    return "MIXED"


def open_png(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    if image.format != "PNG":
        raise ValueError(f"Expected PNG, received {image.format}")
    return image.convert("RGBA")


def pad_with_transparent_canvas(image: Image.Image, target_size: tuple[int, int]):
    """Center an image on a larger transparent canvas without resampling any pixels."""
    source = image.convert("RGBA")
    target_width, target_height = target_size
    source_width, source_height = source.size
    if source_width > target_width or source_height > target_height:
        return None, None
    offset = ((target_width - source_width) // 2, (target_height - source_height) // 2)
    canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
    canvas.paste(source, offset)
    return canvas, offset


def fetch_parallel(urls: dict[str, str], workers: int = 16) -> tuple[dict[str, bytes], dict[str, str]]:
    results: dict[str, bytes] = {}
    errors: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_key = {executor.submit(get_bytes, url): key for key, url in urls.items()}
        for future in as_completed(future_to_key):
            key = future_to_key[future]
            try:
                results[key] = future.result()
            except Exception as exc:
                errors[key] = str(exc)
    return results, errors


def alpha_iou(first: Image.Image, second: Image.Image) -> float:
    if first.size != second.size:
        return 0.0
    a = first.getchannel("A").getdata()
    b = second.getchannel("A").getdata()
    intersection = 0
    union = 0
    for av, bv in zip(a, b):
        aa = av > 24
        bb = bv > 24
        intersection += int(aa and bb)
        union += int(aa or bb)
    return intersection / union if union else 0.0


def train_recolor_models(pairs: list[dict]) -> tuple[dict, dict]:
    """Learn style palette transfer from same-character Global pink/gold image pairs."""
    accumulators = {
        ("PINK", "GOLDEN"): defaultdict(lambda: [0.0, 0.0, 0.0, 0]),
        ("GOLDEN", "PINK"): defaultdict(lambda: [0.0, 0.0, 0.0, 0]),
    }

    def add_sample(direction, source_rgb, target_rgb):
        sh, ss, sv = rgb_to_hsv(source_rgb[0] / 255, source_rgb[1] / 255, source_rgb[2] / 255)
        th, ts, tv = rgb_to_hsv(target_rgb[0] / 255, target_rgb[1] / 255, target_rgb[2] / 255)
        if ss < 0.12 or ts < 0.10 or sv < 0.08:
            return
        key = (int(sh * 72) % 72, min(19, int(ss * 20)))
        values = accumulators[direction][key]
        angle = th * 6.283185307179586
        values[0] += __import__("math").cos(angle)
        values[1] += __import__("math").sin(angle)
        values[2] += ts
        values[3] += 1

    for pair in pairs:
        pink_image = pair["pink"].convert("RGBA")
        gold_image = pair["gold"].convert("RGBA")
        pink_pixels = list(pink_image.getdata())
        gold_pixels = list(gold_image.getdata())
        for index in range(0, min(len(pink_pixels), len(gold_pixels)), 2):
            p = pink_pixels[index]
            g = gold_pixels[index]
            if p[3] < 56 or g[3] < 56:
                continue
            add_sample(("PINK", "GOLDEN"), p[:3], g[:3])
            add_sample(("GOLDEN", "PINK"), g[:3], p[:3])

    models: dict[tuple[str, str], dict] = {}
    for direction, raw_bins in accumulators.items():
        if not raw_bins:
            models[direction] = {"grid": {}, "sample_count": 0}
            continue
        trained = {}
        total_samples = 0
        for key, value in raw_bins.items():
            total_samples += value[3]
            hue = (__import__("math").atan2(value[1], value[0]) / 6.283185307179586) % 1.0
            saturation = value[2] / value[3]
            trained[key] = (hue, saturation)
        # Complete the 72x20 lookup grid with the nearest empirically observed source palette bin.
        complete = {}
        keys = list(trained.keys())
        for hue_bin in range(72):
            for sat_bin in range(20):
                key = (hue_bin, sat_bin)
                if key in trained:
                    complete[key] = trained[key]
                    continue
                best_key = min(
                    keys,
                    key=lambda candidate: min(
                        (hue_bin - candidate[0]) % 72,
                        (candidate[0] - hue_bin) % 72,
                    ) ** 2 + 5 * (sat_bin - candidate[1]) ** 2,
                )
                complete[key] = trained[best_key]
        models[direction] = {"grid": complete, "sample_count": total_samples, "occupied_bins": len(trained)}
    return models[("PINK", "GOLDEN")], models[("GOLDEN", "PINK")]


def recolor(source: Image.Image, model: dict | None) -> Image.Image | None:
    if not model or not model.get("grid"):
        return None
    output = []
    for red, green, blue, alpha in source.convert("RGBA").getdata():
        if alpha < 40:
            output.append((red, green, blue, alpha))
            continue
        hue, saturation, value = rgb_to_hsv(red / 255, green / 255, blue / 255)
        if saturation < 0.12 or value < 0.08:
            output.append((red, green, blue, alpha))
            continue
        key = (int(hue * 72) % 72, min(19, int(saturation * 20)))
        target_hue, target_sat = model["grid"][key]
        rr, gg, bb = hsv_to_rgb(target_hue, max(0.0, min(1.0, target_sat)), value)
        output.append((round(rr * 255), round(gg * 255), round(bb * 255), alpha))
    image = Image.new("RGBA", source.size)
    image.putdata(output)
    return image


def make_contact_sheets(items: list[dict], output_dir: Path, kind: str) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not items:
        return 0
    font = ImageFont.load_default()
    per_page = 12
    cell_w = 300
    cell_h = 184 if kind != "recolor" else 300
    columns = 3
    pages = 0
    for start in range(0, len(items), per_page):
        chunk = items[start:start + per_page]
        rows = (len(chunk) + columns - 1) // columns
        sheet = Image.new("RGB", (columns * cell_w, rows * cell_h), (38, 40, 44))
        draw = ImageDraw.Draw(sheet)
        for offset, item in enumerate(chunk):
            x = (offset % columns) * cell_w
            y = (offset // columns) * cell_h
            draw.text((x + 8, y + 5), item["label"][:46], fill=(255, 255, 255), font=font)
            if kind == "recolor":
                source = item["source"].convert("RGBA")
                target = item["image"].convert("RGBA")
                source.thumbnail((cell_w - 16, 112))
                target.thumbnail((cell_w - 16, 112))
                sheet.paste(source.convert("RGB"), (x + 8, y + 22))
                sheet.paste(target.convert("RGB"), (x + 8, y + 164))
            else:
                image = item["image"].convert("RGBA")
                image.thumbnail((cell_w - 16, 132))
                sheet.paste(image.convert("RGB"), (x + 8, y + 26))
        pages += 1
        name = f"{kind}_{pages:03d}.png"
        sheet.save(output_dir / name, format="PNG", optimize=True)
    return pages


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workbench", default="Name_Workbench")
    parser.add_argument("--repository-root", default=".")
    args = parser.parse_args()
    repo = Path(args.repository_root).resolve()
    wb = repo / args.workbench
    wb.mkdir(parents=True, exist_ok=True)

    # Remove only stale workbench copies previously classified as dimension mismatches.
    # The original Japanese datamine remains untouched, and production files are never removed.
    previous_manifest = wb / "manifest.csv"
    if previous_manifest.is_file():
        unresolved_root = (wb / "04_UNRESOLVED").resolve()
        with previous_manifest.open(newline="", encoding="utf-8-sig") as stream:
            for old_row in csv.DictReader(stream):
                if (old_row.get("generation_method") == "UNRESOLVED"
                        and old_row.get("verification_status") == "DIMENSION_MISMATCH"
                        and old_row.get("output_path")):
                    stale_path = (repo / old_row["output_path"]).resolve()
                    if unresolved_root in stale_path.parents and stale_path.is_file():
                        stale_path.unlink()

    # Download and open the real database read-only. The schema is inspected before selecting columns.
    db_bytes = get_bytes(DB_URL)
    DB_PATH.write_bytes(db_bytes)
    connection = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    table_names = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "unit_data" not in table_names or "unit_profile" not in table_names:
        raise RuntimeError("Required metadata tables were not found.")
    unit_cols = {r[1] for r in connection.execute("PRAGMA table_info(unit_data)")}
    profile_cols = {r[1] for r in connection.execute("PRAGMA table_info(unit_profile)")}
    required = {"unit_id", "rarity", "unit_name", "unit_name_jp"}
    if not required.issubset(unit_cols):
        raise RuntimeError("unit_data schema changed; required columns are missing.")
    if not {"unit_id", "unit_name", "unit_name_jp"}.issubset(profile_cols):
        raise RuntimeError("unit_profile schema changed; required columns are missing.")

    unit_rows = connection.execute(
        "SELECT unit_id, rarity, unit_name, unit_name_jp, original_unit_id FROM unit_data"
    ).fetchall()
    profile_rows = connection.execute(
        "SELECT unit_id, unit_name, unit_name_jp FROM unit_profile"
    ).fetchall()
    by_texture = defaultdict(list)
    for row in unit_rows:
        by_texture[int(row["unit_id"]) // 100].append(row)
    profile_by_id = {int(row["unit_id"]): row for row in profile_rows}

    jp_listing = get_json(JP_API)
    jp_items = sorted(
        [item for item in jp_listing if item.get("type") == "file" and re.fullmatch(r"chara_name_\d+\.png", item["name"])],
        key=lambda item: int(item["name"][11:-4]),
    )
    en_tree = get_json(EN_TREE_API)
    if en_tree.get("truncated"):
        raise RuntimeError("Target English texture tree was truncated.")
    en_items = [
        item for item in en_tree["tree"]
        if item.get("type") == "blob" and item["path"].startswith(EN_PREFIX)
        and re.fullmatch(r"chara_name_\d+\.png", item["path"].rsplit("/", 1)[-1])
    ]

    jp_urls = {
        item["name"]: JP_RAW + quote(item["path"], safe="/")
        for item in jp_items
    }
    en_urls = {
        item["path"]: EN_RAW + quote(item["path"], safe="/")
        for item in en_items
    }
    jp_bytes, jp_errors = fetch_parallel(jp_urls)
    en_bytes, en_errors = fetch_parallel(en_urls)

    jp_images: dict[int, Image.Image] = {}
    jp_hashes: dict[int, str] = {}
    for item in jp_items:
        texture_id = int(item["name"][11:-4])
        if item["name"] in jp_bytes:
            try:
                jp_images[texture_id] = open_png(jp_bytes[item["name"]])
                jp_hashes[texture_id] = sha256(jp_bytes[item["name"]])
            except Exception as exc:
                jp_errors[item["name"]] = str(exc)

    en_images: dict[str, Image.Image] = {}
    en_styles: dict[str, str] = {}
    en_hashes: dict[str, str] = {}
    en_path_by_id = defaultdict(list)
    for item in en_items:
        filename = item["path"].rsplit("/", 1)[-1]
        texture_id = int(filename[11:-4])
        en_path_by_id[texture_id].append(item["path"])
        if item["path"] in en_bytes:
            try:
                image = open_png(en_bytes[item["path"]])
                en_images[item["path"]] = image
                en_styles[item["path"]] = inspect_palette(image)
                en_hashes[item["path"]] = sha256(en_bytes[item["path"]])
            except Exception as exc:
                en_errors[item["path"]] = str(exc)

    def metadata(texture_id: int) -> dict:
        candidates = by_texture.get(texture_id, [])
        names = sorted({str(row["unit_name"] or "").strip() for row in candidates if row["unit_name"]})
        jp_names = sorted({str(row["unit_name_jp"] or "").strip() for row in candidates if row["unit_name_jp"]})
        rarities = sorted({int(row["rarity"]) for row in candidates if row["rarity"] is not None})
        unit_ids = sorted({int(row["unit_id"]) for row in candidates})
        if len(names) == 1 and len(jp_names) == 1 and len(rarities) == 1 and candidates:
            name = names[0]
            rarity = rarities[0]
            style = "GOLDEN" if rarity == 3 else ("PINK" if rarity in (1, 2) else "UNSUPPORTED_RARITY")
            profile_status = "PROFILE_MATCHED"
            profile_issues = []
            for candidate in candidates:
                unit_id = int(candidate["unit_id"])
                profile = profile_by_id.get(unit_id)
                if profile is None:
                    profile_status = "PROFILE_MISSING"
                elif (str(profile["unit_name"]) != str(candidate["unit_name"])
                      or str(profile["unit_name_jp"]) != str(candidate["unit_name_jp"])):
                    profile_status = "PROFILE_MISMATCH"
                    profile_issues.append(unit_id)
            return {
                "valid": True, "name": name, "canonical": canonical_name(name),
                "name_jp": jp_names[0], "rarity": rarity, "style": style,
                "unit_ids": unit_ids, "profile_status": profile_status,
                "profile_mismatches": profile_issues
            }
        return {
            "valid": False, "name": " | ".join(names), "canonical": "",
            "name_jp": " | ".join(jp_names), "rarity": None, "style": "",
            "unit_ids": unit_ids, "profile_status": "NOT_VERIFIED",
            "profile_mismatches": []
        }

    metadata_by_id = {}
    profile_mismatches = []

    def canonical_japanese_name(name: str) -> str:
        return re.sub(r"\s*[（(][^）)]*[）)]$", "", (name or "").strip()).strip()

    for item in jp_items:
        texture_id = int(item["name"][11:-4])
        info = metadata(texture_id)
        metadata_by_id[texture_id] = info
        if info["valid"]:
            for unit_id in info["unit_ids"]:
                prof = profile_by_id.get(unit_id)
                row = next((r for r in by_texture[texture_id] if int(r["unit_id"]) == unit_id), None)
                if prof and row and (
                    str(prof["unit_name"]) != str(row["unit_name"])
                    or str(prof["unit_name_jp"]) != str(row["unit_name_jp"])
                ):
                    profile_mismatches.append({
                        "texture_id": texture_id, "unit_id": unit_id,
                        "unit_data_name": str(row["unit_name"]),
                        "unit_profile_name": str(prof["unit_name"]),
                        "unit_data_name_jp": str(row["unit_name_jp"]),
                        "unit_profile_name_jp": str(prof["unit_name_jp"]),
                    })

    # Existing character folders also resolve exceptional English aliases such as NYKyaru -> Kyaru.
    folders_by_japanese_base = defaultdict(set)
    for path in en_images:
        if "/Crunchyroll/" not in path:
            continue
        parent = path.rsplit("/", 2)[-2]
        if parent == "[Colab]":
            continue
        texture_id = int(path.rsplit("/", 1)[-1][11:-4])
        info = metadata(texture_id)
        if info["valid"]:
            folders_by_japanese_base[canonical_japanese_name(info["name_jp"])].add(parent)
    japanese_folder_alias = {
        key: next(iter(values))
        for key, values in folders_by_japanese_base.items()
        if len(values) == 1
    }
    for info in metadata_by_id.values():
        if not info["valid"]:
            continue
        alias = japanese_folder_alias.get(canonical_japanese_name(info["name_jp"]))
        if alias and alias.casefold() != info["canonical"].casefold():
            info["canonical"] = alias

    # Resolve existing English assets to canonical character identities using the same database key.
    refs_by_character = defaultdict(list)
    source_info = {}
    source_mapping_errors = []
    for path in sorted(en_images):
        texture_id = int(path.rsplit("/", 1)[-1][11:-4])
        info = metadata(texture_id)
        if not info["valid"]:
            source_mapping_errors.append(path)
            continue
        parent = path.rsplit("/", 2)[-2] if "/Crunchyroll/" in path else ""
        canonical = info["canonical"]
        # A real character folder is corroborating evidence; generic buckets are not character names.
        if parent and parent not in {"[Colab]", "New folder"} and parent.casefold() != canonical.casefold():
            canonical = parent
        record = {
            "path": path, "texture_id": texture_id, "canonical": canonical,
            "style": en_styles[path], "image": en_images[path], "sha256": en_hashes[path],
            "bytes": en_bytes[path]
        }
        source_info[path] = record
        if record["style"] in ("PINK", "GOLDEN"):
            refs_by_character[canonical].append(record)

    # Learn the recolor relationship from existing same-character, two-style Global examples.
    calibration_pairs = []
    calibration_details = []
    for character, records in sorted(refs_by_character.items()):
        pink_refs = [r for r in records if r["style"] == "PINK"]
        gold_refs = [r for r in records if r["style"] == "GOLDEN"]
        best = None
        for pink in pink_refs:
            for gold in gold_refs:
                if pink["image"].size != gold["image"].size:
                    continue
                iou = alpha_iou(pink["image"], gold["image"])
                candidate = (iou, pink, gold)
                if best is None or iou > best[0]:
                    best = candidate
        if best and best[0] >= 0.92:
            iou, pink, gold = best
            calibration_pairs.append({"character": character, "pink": pink["image"], "gold": gold["image"]})
            calibration_details.append({
                "character": character, "pink_id": pink["texture_id"],
                "golden_id": gold["texture_id"], "dimensions": f"{pink['image'].width}x{pink['image'].height}",
                "alpha_mask_iou": iou
            })

    pink_to_gold, gold_to_pink = train_recolor_models(calibration_pairs)
    recolor_models = {
        ("PINK", "GOLDEN"): pink_to_gold,
        ("GOLDEN", "PINK"): gold_to_pink
    }

    directories = [
        "01_AUTO_GENERATED/Crunchyroll", "02_RECOLOR_REVIEW/Crunchyroll",
        "03_YOUR_CHORES/Crunchyroll", "04_UNRESOLVED/Crunchyroll",
        "previews/auto_generated", "previews/recolor_review", "previews/manual_chores"
    ]
    for directory in directories:
        (wb / directory).mkdir(parents=True, exist_ok=True)

    manifest_rows = []
    auto_previews = []
    recolor_previews = []
    manual_previews = []
    summary = Counter()
    character_status = defaultdict(lambda: Counter())
    validation_checks = Counter()
    output_hashes = {}
    recolor_failures = []
    unresolved_rows = []
    integration_root = repo / TARGET_PREFIX
    direct_asset_outputs = []

    jp_by_id = {int(item["name"][11:-4]): item for item in jp_items}
    for item in jp_items:
        texture_id = int(item["name"][11:-4])
        filename = item["name"]
        info = metadata_by_id[texture_id]
        if not info["valid"] or info["style"] not in ("PINK", "GOLDEN"):
            character = info["canonical"] or "Unresolved_Character"
            folder = safe_folder(character)
            jp = jp_bytes.get(filename)
            output = wb / "04_UNRESOLVED" / "Crunchyroll" / folder / filename
            if jp:
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(jp)
                preview_image = jp_images.get(texture_id)
                if preview_image:
                    manual_previews.append({"label": f"UNRESOLVED {texture_id} {character}", "image": preview_image})
            row = {
                "unit_id": texture_id, "filename": filename, "character_name": character,
                "rarity": "", "target_style": info["style"], "existing_translation": "NO",
                "source_texture": "Misora-Reference/Datamine/name/" + filename,
                "generation_method": "UNRESOLVED", "output_path": str(output.relative_to(repo)),
                "work_status": "UNRESOLVED", "verification_status": "NEEDS_MAPPING_REVIEW",
                "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                "existing_translation_path": "", "source_sha256": jp_hashes.get(texture_id, ""),
                "output_sha256": sha256(jp) if jp else "", "profile_status": info["profile_status"],
                "notes": "Metadata did not yield one unambiguous character/name/rarity or source bytes were unavailable."
            }
            manifest_rows.append(row)
            summary["UNRESOLVED"] += 1
            character_status[character]["UNRESOLVED"] += 1
            unresolved_rows.append(row)
            continue

        character = info["canonical"]
        folder = safe_folder(character)
        style = info["style"]
        rarity = info["rarity"]
        if filename not in jp_bytes or texture_id not in jp_images:
            output = wb / "04_UNRESOLVED" / "Crunchyroll" / folder / filename
            row = {
                "unit_id": texture_id, "filename": filename, "character_name": character,
                "rarity": rarity, "target_style": style, "existing_translation": "NO",
                "source_texture": "Misora-Reference/Datamine/name/" + filename,
                "generation_method": "UNRESOLVED", "output_path": str(output.relative_to(repo)),
                "work_status": "UNRESOLVED", "verification_status": "SOURCE_DOWNLOAD_FAILED",
                "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                "existing_translation_path": "", "source_sha256": "", "output_sha256": "",
                "profile_status": info["profile_status"], "notes": jp_errors.get(filename, "Japanese source image unavailable.")
            }
            manifest_rows.append(row)
            summary["UNRESOLVED"] += 1
            character_status[character]["UNRESOLVED"] += 1
            unresolved_rows.append(row)
            continue

        jp_image = jp_images[texture_id]
        existing_paths = en_path_by_id.get(texture_id, [])
        if existing_paths:
            path = existing_paths[0]
            style_actual = en_styles.get(path, "DOWNLOAD_ERROR")
            verification = "PASS_EXISTING_STYLE" if style_actual == style else "NEEDS_REVIEW_STYLE_MISMATCH"
            row = {
                "unit_id": texture_id, "filename": filename, "character_name": character,
                "rarity": rarity, "target_style": style, "existing_translation": "YES",
                "source_texture": path, "generation_method": "EXISTING",
                "output_path": path, "work_status": "EXISTING",
                "verification_status": verification,
                "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                "existing_translation_path": path, "source_sha256": en_hashes.get(path, ""),
                "output_sha256": en_hashes.get(path, ""), "profile_status": info["profile_status"],
                "notes": f"Preserved in its current location; observed palette={style_actual}."
            }
            manifest_rows.append(row)
            summary["EXISTING"] += 1
            character_status[character]["EXISTING"] += 1
            validation_checks["EXISTING_PNG_INSPECTED"] += 1
            if verification != "PASS_EXISTING_STYLE":
                validation_checks["EXISTING_STYLE_MISMATCH"] += 1
            continue

        candidates = [r for r in refs_by_character.get(character, []) if r["style"] == style]
        candidates.sort(key=lambda r: (r["texture_id"], r["path"]))
        if candidates:
            source = candidates[0]
            generated = source["image"].copy()
            padding_offset = (0, 0)
            generation_method = "COPY"
            verification = "PASS_PIXEL_IDENTICAL"
            notes = "Copied from same canonical character and matching palette; byte-for-byte identical."
            if source["image"].size != jp_image.size:
                generated, padding_offset = pad_with_transparent_canvas(source["image"], jp_image.size)
                if generated is None:
                    status = "UNRESOLVED"
                    output = wb / "04_UNRESOLVED" / "Crunchyroll" / folder / filename
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(jp_bytes[filename])
                    row = {
                        "unit_id": texture_id, "filename": filename, "character_name": character,
                        "rarity": rarity, "target_style": style, "existing_translation": "NO",
                        "source_texture": source["path"], "generation_method": "UNRESOLVED",
                        "output_path": str(output.relative_to(repo)), "work_status": status,
                        "verification_status": "DIMENSION_MISMATCH",
                        "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                        "existing_translation_path": "", "source_sha256": source["sha256"],
                        "output_sha256": sha256(jp_bytes[filename]), "profile_status": info["profile_status"],
                        "notes": f"Cannot fit English reference {source['image'].size} onto smaller Japanese canvas {jp_image.size} without resizing."
                    }
                    manifest_rows.append(row)
                    summary[status] += 1
                    character_status[character][status] += 1
                    unresolved_rows.append(row)
                    continue
                generation_method = "COPY_PAD"
                verification = "PASS_CENTERED_TRANSPARENT_PADDING"
                notes = (
                    f"Same-character, same-style Global English source ({source['image'].width}x{source['image'].height}) "
                    f"centered at offset {padding_offset} on a transparent Japanese-sized canvas ({jp_image.width}x{jp_image.height}). "
                    "The source pixels were not resized or resampled."
                )

            if generation_method == "COPY":
                data = source["bytes"]
            else:
                buffer = io.BytesIO()
                generated.save(buffer, format="PNG", optimize=True)
                data = buffer.getvalue()

            # Validate the entire output against an exact transparent canvas + original source pixels.
            expected = Image.new("RGBA", jp_image.size, (0, 0, 0, 0))
            expected.paste(source["image"].convert("RGBA"), padding_offset)
            if generated.size != jp_image.size or generated.tobytes() != expected.tobytes():
                raise RuntimeError(f"Canvas-padding pixel validation failed for {filename}")
            digest = sha256(data)
            if generation_method == "COPY" and digest != source["sha256"]:
                raise RuntimeError(f"Direct-copy SHA mismatch for {filename}")

            stage = wb / "01_AUTO_GENERATED" / "Crunchyroll" / folder / filename
            integration = integration_root / folder / filename
            stage.parent.mkdir(parents=True, exist_ok=True)
            integration.parent.mkdir(parents=True, exist_ok=True)
            if integration.exists() and integration.read_bytes() != data:
                raise RuntimeError(f"Refusing to overwrite a different existing target asset: {integration}")
            stage.write_bytes(data)
            if not integration.exists():
                integration.write_bytes(data)
            staged_image = open_png(stage.read_bytes())
            if staged_image.size != jp_image.size or staged_image.tobytes() != expected.tobytes():
                raise RuntimeError(f"Generated image validation failed for {filename}")

            output_hashes[texture_id] = digest
            direct_asset_outputs.append(str(integration.relative_to(repo)))
            auto_previews.append({
                "label": f"{character} | {texture_id:04d} from {source['texture_id']:04d} ({generation_method})",
                "image": generated
            })
            row = {
                "unit_id": texture_id, "filename": filename, "character_name": character,
                "rarity": rarity, "target_style": style, "existing_translation": "NO",
                "source_texture": source["path"], "generation_method": generation_method,
                "output_path": str(integration.relative_to(repo)), "work_status": "AUTO_GENERATED",
                "verification_status": verification,
                "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                "existing_translation_path": "", "source_sha256": source["sha256"],
                "output_sha256": digest, "profile_status": info["profile_status"],
                "notes": notes
            }
            manifest_rows.append(row)
            summary["AUTO_GENERATED"] += 1
            character_status[character]["AUTO_GENERATED"] += 1
            if generation_method == "COPY":
                validation_checks["COPY_HASH_IDENTICAL"] += 1
                validation_checks["COPY_DIMENSIONS_MATCH"] += 1
            else:
                validation_checks["PADDED_COPY_DIMENSIONS_MATCH"] += 1
                validation_checks["PADDED_COPY_SOURCE_PIXELS_PRESERVED"] += 1
                validation_checks["PADDED_COPY_OUTSIDE_ALPHA_TRANSPARENT"] += 1
            continue

        opposite = "GOLDEN" if style == "PINK" else "PINK"
        opposite_candidates = [r for r in refs_by_character.get(character, []) if r["style"] == opposite]
        opposite_candidates.sort(key=lambda r: (r["texture_id"], r["path"]))
        if opposite_candidates:
            source = opposite_candidates[0]
            model = recolor_models.get((opposite, style))
            generated = recolor(source["image"], model)
            if generated is None:
                # Do not invent a hue shift without a calibration model.
                status = "UNRESOLVED"
                output = wb / "04_UNRESOLVED" / "Crunchyroll" / folder / filename
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(jp_bytes[filename])
                row = {
                    "unit_id": texture_id, "filename": filename, "character_name": character,
                    "rarity": rarity, "target_style": style, "existing_translation": "NO",
                    "source_texture": source["path"], "generation_method": "UNRESOLVED",
                    "output_path": str(output.relative_to(repo)), "work_status": status,
                    "verification_status": "NO_CALIBRATED_RECOLOR_MODEL",
                    "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                    "existing_translation_path": "", "source_sha256": source["sha256"],
                    "output_sha256": sha256(jp_bytes[filename]), "profile_status": info["profile_status"],
                    "notes": "No empirical same-character pink/golden pair was available to calibrate a safe palette transform."
                }
                manifest_rows.append(row)
                summary[status] += 1
                character_status[character][status] += 1
                unresolved_rows.append(row)
                continue

            actual_style = inspect_palette(generated)
            same_alpha = list(generated.getchannel("A").getdata()) == list(source["image"].getchannel("A").getdata())
            verification = "NEEDS_VISUAL_REVIEW"
            padding_offset = (0, 0)
            final_image = generated
            padded = False
            padding_valid = False
            notes = (
                f"Deterministic palette transfer trained on {len(calibration_pairs)} same-character pink/golden reference pairs; "
                f"source palette={opposite}; output classifier={actual_style}; source alpha preserved={same_alpha}. "
            )
            if generated.size != source["image"].size or not same_alpha:
                verification = "FAILED_STRUCTURE"
                notes += "Recolor structural validation failed. "
            elif actual_style != style:
                verification = "NEEDS_VISUAL_REVIEW_STYLE_UNCERTAIN"
                notes += "Palette classifier did not confidently identify the requested target style. "
            if generated.size != jp_image.size:
                final_image, padding_offset = pad_with_transparent_canvas(generated, jp_image.size)
                if final_image is None:
                    verification = "FAILED_STRUCTURE"
                    notes += (
                        f"Cannot fit recolored EN image {generated.size} onto JP canvas {jp_image.size} "
                        "without resizing. "
                    )
                    final_image = generated
                else:
                    padded = True
                    expected = Image.new("RGBA", jp_image.size, (0, 0, 0, 0))
                    expected.paste(generated.convert("RGBA"), padding_offset)
                    padding_valid = final_image.tobytes() == expected.tobytes()
                    if not padding_valid:
                        verification = "FAILED_STRUCTURE"
                    notes += (
                        f"After recoloring, artwork was centered at offset {padding_offset} on an exact "
                        f"{jp_image.width}x{jp_image.height} transparent JP canvas; "
                        f"source pixels preserved={padding_valid}; no resizing was performed. "
                    )
            notes += "Not integrated until a human visual review accepts the result."

            recolored_bytes = io.BytesIO()
            final_image.save(recolored_bytes, format="PNG", optimize=True)
            data = recolored_bytes.getvalue()
            stage = wb / "02_RECOLOR_REVIEW" / "Crunchyroll" / folder / filename
            stage.parent.mkdir(parents=True, exist_ok=True)
            stage.write_bytes(data)
            recolor_previews.append({
                "label": f"{character} | {texture_id:04d} {opposite}->{style} from {source['texture_id']:04d}",
                "source": source["image"], "image": final_image
            })
            row = {
                "unit_id": texture_id, "filename": filename, "character_name": character,
                "rarity": rarity, "target_style": style, "existing_translation": "NO",
                "source_texture": source["path"], "generation_method": "RECOLOR_PAD" if padded else "RECOLOR",
                "output_path": str(stage.relative_to(repo)), "work_status": "RECOLOR_REVIEW",
                "verification_status": verification,
                "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
                "existing_translation_path": "", "source_sha256": source["sha256"],
                "output_sha256": sha256(data), "profile_status": info["profile_status"],
                "notes": notes
            }
            manifest_rows.append(row)
            summary["RECOLOR_REVIEW"] += 1
            character_status[character]["RECOLOR_REVIEW"] += 1
            validation_checks["RECOLOR_DIMENSIONS_PRESERVED"] += int(generated.size == source["image"].size)
            validation_checks["RECOLOR_ALPHA_PRESERVED"] += int(same_alpha)
            if padded:
                validation_checks["RECOLOR_PADDED_DIMENSIONS_MATCH"] += int(final_image.size == jp_image.size)
                validation_checks["RECOLOR_PADDED_SOURCE_PIXELS_PRESERVED"] += int(padding_valid)
                validation_checks["RECOLOR_PADDED_OUTSIDE_ALPHA_TRANSPARENT"] += int(padding_valid)
            if verification != "NEEDS_VISUAL_REVIEW":
                recolor_failures.append(row)
            continue

        # A verified mapping exists, but no Global English visual template exists for this character.
        output = wb / "03_YOUR_CHORES" / "Crunchyroll" / folder / filename
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(jp_bytes[filename])
        manual_previews.append({"label": f"{character} | {texture_id:04d} | MANUAL", "image": jp_image})
        row = {
            "unit_id": texture_id, "filename": filename, "character_name": character,
            "rarity": rarity, "target_style": style, "existing_translation": "NO",
            "source_texture": "Misora-Reference/Datamine/name/" + filename,
            "generation_method": "MANUAL", "output_path": str(output.relative_to(repo)),
            "work_status": "MANUAL_REQUIRED", "verification_status": "PASS_SOURCE_COPIED",
            "variant_unit_ids": ";".join(map(str, info["unit_ids"])),
            "existing_translation_path": "", "source_sha256": jp_hashes[texture_id],
            "output_sha256": sha256(jp_bytes[filename]), "profile_status": info["profile_status"],
            "notes": "No existing Global English reference for this canonical character; original Japanese source copied unchanged."
        }
        manifest_rows.append(row)
        summary["MANUAL_REQUIRED"] += 1
        character_status[character]["MANUAL_REQUIRED"] += 1
        validation_checks["MANUAL_SOURCE_COPIED_IDENTICALLY"] += 1

    # Audit which manual character groups can be translated once and safely replicated.
    manual_groups = defaultdict(list)
    for row in manifest_rows:
        if row["work_status"] == "MANUAL_REQUIRED":
            manual_groups[row["character_name"]].append(row)

    manual_replica_plan = []
    for character, group_rows in sorted(manual_groups.items()):
        group_rows = sorted(group_rows, key=lambda row: int(row["unit_id"]))
        texture_ids = [int(row["unit_id"]) for row in group_rows]
        dimensions = [jp_images[texture_id].size for texture_id in texture_ids]
        common_size = (max(size[0] for size in dimensions), max(size[1] for size in dimensions))
        normalized_images = []
        all_fit = True
        for texture_id in texture_ids:
            normalized, _ = pad_with_transparent_canvas(jp_images[texture_id], common_size)
            if normalized is None:
                all_fit = False
                break
            normalized_images.append(normalized)
        if all_fit and normalized_images and all(
            item.tobytes() == normalized_images[0].tobytes() for item in normalized_images[1:]
        ):
            source_equivalence = (
                "PIXEL_IDENTICAL" if len(set(dimensions)) == 1
                else "IDENTICAL_AFTER_CENTER_PADDING"
            )
        else:
            source_equivalence = "VISUAL_REVIEW_REQUIRED"
        styles = sorted({row["target_style"] for row in group_rows})
        if len(texture_ids) == 1:
            readiness = "NO_DUPLICATES_NEEDED"
        elif source_equivalence in {"PIXEL_IDENTICAL", "IDENTICAL_AFTER_CENTER_PADDING"} and len(styles) == 1:
            readiness = "SAFE_AFTER_SINGLE_MASTER_TRANSLATION"
        else:
            readiness = "REVIEW_BEFORE_REPLICATING"
        manual_replica_plan.append({
            "character_name": character,
            "master_texture_id": texture_ids[0],
            "replica_texture_ids": ";".join(map(str, texture_ids[1:])),
            "all_texture_ids": ";".join(map(str, texture_ids)),
            "variant_count": len(texture_ids),
            "additional_replica_count": max(0, len(texture_ids) - 1),
            "target_styles": ";".join(styles),
            "source_dimensions": ";".join(
                f"{texture_id}:{image_size[0]}x{image_size[1]}"
                for texture_id, image_size in zip(texture_ids, dimensions)
            ),
            "source_equivalence": source_equivalence,
            "replica_readiness": readiness,
            "notes": (
                "Translate the master texture once, then create unit-ID replicas at each Japanese canvas size."
                if readiness == "SAFE_AFTER_SINGLE_MASTER_TRANSLATION"
                else "Do not bulk-replicate until this source group has been visually reviewed."
            )
        })
    with (wb / "manual_replica_plan.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(manual_replica_plan[0].keys()) if manual_replica_plan else [
            "character_name", "master_texture_id", "replica_texture_ids", "all_texture_ids",
            "variant_count", "additional_replica_count", "target_styles", "source_dimensions",
            "source_equivalence", "replica_readiness", "notes"
        ])
        writer.writeheader()
        writer.writerows(manual_replica_plan)
    safe_replica_groups = sum(
        1 for row in manual_replica_plan if row["replica_readiness"] == "SAFE_AFTER_SINGLE_MASTER_TRANSLATION"
    )
    safe_replica_ids = sum(
        int(row["additional_replica_count"]) for row in manual_replica_plan
        if row["replica_readiness"] == "SAFE_AFTER_SINGLE_MASTER_TRANSLATION"
    )

    # Every source ID must appear exactly once in the manifest.
    ids_in_manifest = [int(row["unit_id"]) for row in manifest_rows]
    if len(ids_in_manifest) != len(jp_items) or len(set(ids_in_manifest)) != len(jp_items):
        raise RuntimeError("Manifest completeness/uniqueness validation failed.")

    manifest_rows.sort(key=lambda row: int(row["unit_id"]))
    fields = [
        "unit_id", "filename", "character_name", "rarity", "target_style",
        "existing_translation", "source_texture", "generation_method", "output_path",
        "work_status", "verification_status", "variant_unit_ids",
        "existing_translation_path", "source_sha256", "output_sha256",
        "profile_status", "notes"
    ]
    with (wb / "manifest.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(manifest_rows)

    coverage_rows = []
    for character in sorted(character_status):
        statuses = character_status[character]
        all_for_char = [r for r in manifest_rows if r["character_name"] == character]
        coverage_rows.append({
            "character_name": character,
            "total_unit_ids": len(all_for_char),
            "existing": statuses["EXISTING"],
            "auto_generated": statuses["AUTO_GENERATED"],
            "recolor_review": statuses["RECOLOR_REVIEW"],
            "manual_required": statuses["MANUAL_REQUIRED"],
            "unresolved": statuses["UNRESOLVED"],
            "pink_ids": sum(1 for r in all_for_char if r["target_style"] == "PINK"),
            "golden_ids": sum(1 for r in all_for_char if r["target_style"] == "GOLDEN")
        })
    with (wb / "coverage_matrix.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(coverage_rows[0].keys()))
        writer.writeheader()
        writer.writerows(coverage_rows)

    auto_pages = make_contact_sheets(auto_previews, wb / "previews" / "auto_generated", "auto")
    recolor_pages = make_contact_sheets(recolor_previews, wb / "previews" / "recolor_review", "recolor")
    manual_pages = make_contact_sheets(manual_previews, wb / "previews" / "manual_chores", "manual")

    manual_characters = sorted(
        {row["character_name"] for row in manifest_rows if row["work_status"] == "MANUAL_REQUIRED"}
    )
    unresolved_characters = sorted(
        {row["character_name"] for row in manifest_rows if row["work_status"] == "UNRESOLVED"}
    )
    copy_count = summary["AUTO_GENERATED"]
    recolor_count = summary["RECOLOR_REVIEW"]
    manual_count = summary["MANUAL_REQUIRED"]
    existing_count = summary["EXISTING"]
    unresolved_count = summary["UNRESOLVED"]

    readme = [
        "# Name Texture Localization Workbench", "",
        "This workbench is generated from the Japanese Name texture datamine, the current Global English assets, and the actual Kyouka-Reference SQLite metadata.",
        "",
        "## Processing totals", "",
        f"- Japanese source IDs: {len(jp_items)}",
        f"- Already translated IDs preserved: {existing_count}",
        f"- New direct copies and transparent-canvas copies generated and integrated: {copy_count}",
        f"- Recolors generated for visual review only: {recolor_count}",
        f"- Genuine manual localization tasks: {manual_count}",
        f"- Unresolved IDs: {unresolved_count}",
        f"- Canonical character folders requiring manual work: {len(manual_characters)}",
        "",
        "## Folder guide", "",
        "- 01_AUTO_GENERATED: same-character, matching-style Global English copies. When the Japanese canvas is larger, the original English pixels are centered on an exact-size transparent canvas without resizing; accepted outputs are also integrated into the game's Crunchyroll character folders.",
        "- 02_RECOLOR_REVIEW: deterministic palette transfers based on measured same-character Global Pink/Golden reference pairs. These are staging outputs only and were not integrated into the game directory.",
        "- 03_YOUR_CHORES: only characters with no usable Global English template in either supported style. Original Japanese source textures are preserved here unchanged. See manual_replica_plan.csv to identify groups that can be covered by one manually translated master plus safe unit-ID replicas.",
        "- 04_UNRESOLVED: metadata, source, dimension, or calibration failures. No unsupported mapping is fabricated.",
        "- previews: contact sheets for quick visual review.",
        "",
        "## Character identity handling", "",
        "The metadata records costume variants such as Hiyori (New Year) and Pecorine (Summer), while the actual Name images display only the base character name. A trailing parenthetical qualifier is therefore collapsed for folder grouping; the per-unit starting rarity remains independent and determines the target palette.",
        "",
        "## Manual variant replication", "",
        "See manual_replica_plan.csv for per-character source-equivalence checks. Groups marked SAFE_AFTER_SINGLE_MASTER_TRANSLATION can be localized once at the listed master ID, then replicated to the remaining IDs while matching each Japanese canvas with transparent padding. No English lettering is fabricated for these groups; the first translated master must be supplied manually.", "",
        "## Style mapping", "",
        "- Starting rarity 1 or 2: Pink.",
        "- Starting rarity 3: Golden.",
        "- Other rarity values are not automatically assigned.",
        "",
        "## Human review rule", "",
        "Every file in 02_RECOLOR_REVIEW remains unapproved until visually checked. Structural checks do not prove perfect color/style fidelity. Do not treat these assets as production-ready until reviewed.",
        "",
        "## Manual workload folders", "",
    ]
    if manual_characters:
        readme.extend([f"- Crunchyroll/{safe_folder(name)}/" for name in manual_characters])
    else:
        readme.append("None.")
    readme.extend(["", "## Source references", "", f"- Japanese textures: {JP_API}", f"- Global English textures: {EN_PREFIX}", f"- Metadata database: {DB_URL}", ""])
    (wb / "README.md").write_text("\n".join(readme), encoding="utf-8")

    # Keep workbench review directories self-describing even when a category has no files.
    (wb / "04_UNRESOLVED" / "README.md").write_text(
        "No unresolved items were generated." if unresolved_count == 0
        else f"{unresolved_count} items require investigation. See manifest.csv and validation_report.md.",
        encoding="utf-8"
    )
    (wb / "02_RECOLOR_REVIEW" / "README.md").write_text(
        f"{recolor_count} deterministic recolors are staged here. Each requires human visual review before integration. "
        f"Calibration used {len(calibration_pairs)} same-character Pink/Golden pairs with alpha-mask IoU >= 0.92.",
        encoding="utf-8"
    )
    (wb / "03_YOUR_CHORES" / "README.md").write_text(
        f"{manual_count} Japanese source textures grouped into {len(manual_characters)} character folders. "
        "These characters had no usable Global English template in either supported style.",
        encoding="utf-8"
    )

    validation = [
        "# Name Texture Validation Report", "",
        "## Summary", "",
        "| Work status | IDs |",
        "|---|---:|",
        f"| EXISTING | {existing_count} |",
        f"| AUTO_GENERATED | {copy_count} |",
        f"| RECOLOR_REVIEW | {recolor_count} |",
        f"| MANUAL_REQUIRED | {manual_count} |",
        f"| UNRESOLVED | {unresolved_count} |",
        f"| TOTAL | {len(manifest_rows)} |",
        "",
        "## Automated checks", "",
        "| Check | Result |",
        "|---|---:|",
        f"| Source PNG IDs inventoried | {len(jp_items)} |",
        f"| Unique manifest IDs | {len(set(ids_in_manifest))} |",
        f"| Metadata mappings accepted | {sum(1 for r in manifest_rows if r['character_name'] != 'Unresolved_Character' and r['rarity'] != '')} |",
        f"| Direct-copy outputs with identical SHA-256 | {validation_checks['COPY_HASH_IDENTICAL']} |",
        f"| Direct-copy dimension checks passed | {validation_checks['COPY_DIMENSIONS_MATCH']} |",
        f"| Transparent-padded copy dimension checks passed | {validation_checks['PADDED_COPY_DIMENSIONS_MATCH']} |",
        f"| Transparent-padded copy source pixels preserved | {validation_checks['PADDED_COPY_SOURCE_PIXELS_PRESERVED']} |",
        f"| Transparent-padded copy outside alpha fully transparent | {validation_checks['PADDED_COPY_OUTSIDE_ALPHA_TRANSPARENT']} |",
        f"| Recolor source-dimension checks passed | {validation_checks['RECOLOR_DIMENSIONS_PRESERVED']} |",
        f"| Recolor alpha-preservation checks passed | {validation_checks['RECOLOR_ALPHA_PRESERVED']} |",
        f"| Recolor transparent-padded target dimension checks passed | {validation_checks['RECOLOR_PADDED_DIMENSIONS_MATCH']} |",
        f"| Recolor transparent-padded source-pixel checks passed | {validation_checks['RECOLOR_PADDED_SOURCE_PIXELS_PRESERVED']} |",
        f"| Recolor transparent-padded outside-alpha checks passed | {validation_checks['RECOLOR_PADDED_OUTSIDE_ALPHA_TRANSPARENT']} |",
        f"| Manual source copies preserved byte-identically | {validation_checks['MANUAL_SOURCE_COPIED_IDENTICALLY']} |",
        f"| Existing files overwritten | 0 |",
        "",
        "## Recolor calibration", "",
        f"- Usable same-character Pink/Golden pairs: {len(calibration_pairs)}",
        f"- Pink-to-Golden training samples: {pink_to_gold.get('sample_count', 0):,}",
        f"- Golden-to-Pink training samples: {gold_to_pink.get('sample_count', 0):,}",
        "",
        "| Character | Pink reference ID | Golden reference ID | Dimensions | Alpha mask IoU |",
        "|---|---:|---:|---|---:|",
    ]
    for pair in calibration_details:
        validation.append(
            f"| {pair['character']} | {pair['pink_id']} | {pair['golden_id']} | {pair['dimensions']} | {pair['alpha_mask_iou']:.4f} |"
        )
    validation.extend([
        "",
        "All recolors preserve the source alpha channel and original source dimensions. When a JP target canvas is larger, the recolored pixels are centered on an exact-size transparent canvas without resizing. All recolors remain in 02_RECOLOR_REVIEW until human visual review.",
        "",
        "## Profile cross-reference differences", "",
    ])
    if profile_mismatches:
        for mismatch in profile_mismatches:
            validation.append(
                f"- Texture {mismatch['texture_id']} / unit {mismatch['unit_id']}: "
                f"unit_data {mismatch['unit_data_name_jp']} vs unit_profile {mismatch['unit_profile_name_jp']}."
            )
    else:
        validation.append("None.")
    validation.extend([
        "", "## Manual variant replica audit", "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Manual character groups audited | {len(manual_replica_plan)} |",
        f"| Groups safe after one master translation | {safe_replica_groups} |",
        f"| Additional unit-ID replicas covered by safe groups | {safe_replica_ids} |",
        "- Full per-character details are in manual_replica_plan.csv.",
        "- A replica is marked safe only when Japanese source pixels are identical, either at the same dimensions or after centered transparent padding, and all target IDs share one style.",
        "", "## Failed or uncertain checks", ""
    ])
    if recolor_failures:
        for row in recolor_failures:
            validation.append(
                f"- Recolor {row['unit_id']} ({row['character_name']}): {row['verification_status']} — {row['notes']}"
            )
    else:
        validation.append("No structural recolor failures or uncertain palette-classifier outcomes.")
    if unresolved_rows:
        for row in unresolved_rows:
            validation.append(
                f"- Unit {row['unit_id']} ({row['character_name']}): {row['verification_status']} — {row['notes']}"
            )
    if en_errors:
        validation.append(f"- Existing English downloads/decodes failed: {len(en_errors)}.")
    if jp_errors:
        validation.append(f"- Japanese source downloads/decodes failed: {len(jp_errors)}.")
    validation.extend([
        "",
        "## Preserved existing assets outside the datamine list", "",
        "The following English unit IDs were found in the target Name tree but not in the 352 Japanese source list: "
        + ", ".join(str(i) for i in sorted(set(en_path_by_id) - set(jp_by_id))) + ". They were not moved or modified.",
        "",
        "## Manual localization folders", "",
    ])
    if manual_characters:
        validation.extend([f"- Crunchyroll/{safe_folder(name)}/" for name in manual_characters])
    else:
        validation.append("None.")
    validation.extend(["", "## Preview sheets", "",
        f"- Auto-generated: {auto_pages} sheet(s)",
        f"- Recolor review: {recolor_pages} sheet(s)",
        f"- Manual chores: {manual_pages} sheet(s)",
        "",
        "## Scope and limitations", "",
        "- Metadata names were read from the actual unit_data table after schema inspection; unit_id // 100 was tested against every Japanese filename.",
        "- Parenthetical costume/variant qualifiers were collapsed to canonical character folder names because the Japanese and English texture pairs visibly render only the base character label.",
        "- Rarity is taken from the matched unit_data row, not inferred from image color.",
        "- Existing Global English assets were left in place, including root and New folder assets.",
        "- Recolor candidates need human visual acceptance; a classifier pass alone is not a quality approval.",
        "- No unresolved mapping is guessed or silently omitted.",
        ""
    ])
    (wb / "validation_report.md").write_text("\n".join(validation), encoding="utf-8")

    # Preserve machine-readable source and processing detail.
    with (wb / "asset_inventory.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["file", "source", "size_bytes", "sha256", "palette"])
        for item in jp_items:
            texture_id = int(item["name"][11:-4])
            data = jp_bytes.get(item["name"], b"")
            writer.writerow([item["name"], "Misora-Reference/Datamine/name", len(data), jp_hashes.get(texture_id, ""), inspect_palette(jp_images[texture_id]) if texture_id in jp_images else "UNAVAILABLE"])
        for path in sorted(en_images):
            data = en_bytes[path]
            writer.writerow([path.rsplit("/", 1)[-1], path, len(data), en_hashes[path], en_styles[path]])

    connection.close()
    print(json.dumps({
        "source_ids": len(jp_items), "status": dict(summary),
        "direct_copies": copy_count, "recolors": recolor_count,
        "manual": manual_count, "unresolved": unresolved_count,
        "padded_copies": validation_checks["PADDED_COPY_DIMENSIONS_MATCH"],
        "manual_replica_safe_groups": safe_replica_groups,
        "manual_replica_additional_ids": safe_replica_ids,
        "manual_characters": len(manual_characters),
        "calibration_pairs": len(calibration_pairs),
        "recolor_models": {
            "pink_to_golden_samples": pink_to_gold.get("sample_count", 0),
            "golden_to_pink_samples": gold_to_pink.get("sample_count", 0)
        },
        "palette_counts": dict(Counter(en_styles.values())),
        "jp_download_errors": len(jp_errors), "english_download_errors": len(en_errors),
        "direct_integration_files": len(direct_asset_outputs)
    }, indent=2))


if __name__ == "__main__":
    main()
