#!/usr/bin/env python3
"""Automated Name texture localization pipeline for PriconneRe-TL.

Implements Option 1 folder layout under src/BepInEx/Translation/en/Other/Alpha/Name:
  - Crunchyroll/<Character>/ : untouched official Global assets (read-only)
  - Generated/<Character>/   : auto-cloned exact (character, style, dimensions) matches
  - Custom/<Character>/      : user-created and promoted/approved custom assets

Unreviewed recolors, optional rendered drafts, and audit reports are staged
outside src/ under _work/name_localization/ so unfinished files never leak into
release archives or cause AlphaSwap.dll filename collisions.
"""

from __future__ import annotations

import argparse
import colorsys
import csv
import hashlib
import html
import math
import os
import re
import shutil
import sqlite3
import struct
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

try:
    from PIL import Image, ImageDraw, ImageFont

    PIL_AVAILABLE = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]
    PIL_AVAILABLE = False


CHARA_NAME_RE = re.compile(r"^chara_name_(\d+)\.png$", re.IGNORECASE)
PAREN_SUFFIX_RE = re.compile(r"\s*[\(\uFF08]([^\)\uFF09]+)[\)\uFF09]\s*$")
INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*]+')

# Parenthetical tags that denote a distinct collaboration character rather than
# a seasonal/costume variant of an existing Princess Connect character.
COLLAB_SUFFIX_MARKERS = (
    "im@s",
    "imas",
    "deremas",
    "re:zero",
    "shadowverse",
    "granblue",
    "gbf",
    "zombie land saga",
    "zls",
    "love live",
    "konosuba",
    "danmachi",
    "collab",
    "colab",
)

# Directories inside src/.../Name/ excluded from active release builds in
# .github/workflows/release.yml (-xr!New folder, [Dump], Template).
EXCLUDED_RELEASE_DIRS = {"new folder", "[dump]", "template"}

STYLE_PINK = "PINK"
STYLE_GOLDEN = "GOLDEN"
STYLE_UNKNOWN = "UNKNOWN"
STYLE_MIXED = "MIXED"

BUCKET_EXISTING = "EXISTING"
BUCKET_EXACT_MATCH = "EXACT_MATCH"
BUCKET_NEEDS_RECOLOR = "NEEDS_RECOLOR"
BUCKET_MISSING_MASTER = "MISSING_MASTER"
BUCKET_SPECIAL_STYLE = "SPECIAL_STYLE_REVIEW"


@dataclass(frozen=True)
class UnitRecord:
    """Resolved metadata for a single 4-digit chara_name texture ID."""

    texture_id: int
    unit_ids: tuple[int, ...]
    original_unit_ids: tuple[int, ...]
    unit_name: str
    unit_name_jp: str
    rarity: Optional[int]
    target_style: str
    base_character: str
    character_key: str
    folder_name: str
    is_collab: bool
    is_duo: bool
    mapping_status: str
    profile_status: str
    profile_mismatches: tuple[str, ...] = ()


@dataclass(frozen=True)
class AssetInfo:
    """Metadata for a single PNG file on disk."""

    texture_id: int
    path: Path
    relative_path: str
    width: int
    height: int
    sha256: str
    palette: str
    pink_pixels: int
    gold_pixels: int
    provenance: str
    folder_hint: str
    in_excluded_dir: bool


@dataclass(frozen=True)
class PaletteCalibration:
    """Calibrated HSV band centers for deterministic Pink <-> Golden transfer."""

    pink_hue: float = 340.0
    pink_sat: float = 0.62
    pink_val: float = 0.92
    gold_hue: float = 42.0
    gold_sat: float = 0.72
    gold_val: float = 0.95
    pair_count: int = 0


@dataclass
class TriageDecision:
    """Processing result for a single datamined JP texture ID."""

    texture_id: int
    filename: str
    jp_path: Path
    jp_dimensions: str
    jp_palette: str
    jp_sha256: str
    unit_name: str
    unit_name_jp: str
    base_character: str
    folder_name: str
    rarity: Optional[int]
    target_style: str
    mapping_status: str
    profile_status: str
    bucket: str
    reason: str
    source_en_path: Optional[Path] = None
    source_en_style: str = ""
    output_path: Optional[Path] = None
    applied: bool = False
    recolored: bool = False
    draft_rendered: bool = False
    is_collab: bool = False
    is_duo: bool = False
    in_new_folder: bool = False
    extra_notes: list[str] = field(default_factory=list)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_png_dimensions(path: Path) -> tuple[int, int]:
    """Read (width, height) directly from a PNG IHDR chunk without Pillow."""
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"Invalid PNG header: {path}")
    width, height = struct.unpack(">II", header[16:24])
    return int(width), int(height)


def classify_png_palette(path: Path) -> tuple[str, int, int]:
    """Classify dominant opaque chromatic hue band (PINK, GOLDEN, MIXED, UNKNOWN)."""
    if not PIL_AVAILABLE:
        return STYLE_UNKNOWN, 0, 0
    try:
        with Image.open(path) as img:
            rgba = img.convert("RGBA")
            pink = 0
            gold = 0
            for red, green, blue, alpha in rgba.getdata():
                if alpha < 40:
                    continue
                hue, sat, val = colorsys.rgb_to_hsv(red / 255.0, green / 255.0, blue / 255.0)
                if sat < 0.22 or val < 0.20:
                    continue
                deg = hue * 360.0
                if deg >= 315.0 or deg <= 14.0:
                    pink += 1
                elif 18.0 <= deg <= 68.0:
                    gold += 1
            total = pink + gold
            if total < 10:
                return STYLE_UNKNOWN, pink, gold
            if pink / total >= 0.65:
                return STYLE_PINK, pink, gold
            if gold / total >= 0.65:
                return STYLE_GOLDEN, pink, gold
            return STYLE_MIXED, pink, gold
    except Exception:
        return STYLE_UNKNOWN, 0, 0


def parse_texture_id(filename: str) -> Optional[int]:
    """Extract numeric texture ID from chara_name_<id>.png."""
    match = CHARA_NAME_RE.match(filename)
    return int(match.group(1)) if match else None


def sanitize_folder_name(name: str) -> str:
    """Produce a safe, normalized cross-platform folder name."""
    cleaned = INVALID_FS_CHARS_RE.sub("_", name).strip().strip(".")
    if not cleaned:
        return "Unknown"
    if cleaned.islower() and cleaned.isalpha():
        return cleaned.capitalize()
    return cleaned


def resolve_character_identity(
    unit_name: str,
    texture_id: int,
    known_collab_names: set[str],
    preferred_folder_map: dict[str, str],
) -> tuple[str, str, str, bool, bool]:
    """Return (base_character, character_key, folder_name, is_collab, is_duo).

    Strips seasonal/costume parentheticals while protecting collab characters
    (for example Rin vs. Rin (IM@S CG)) and multi-character duo units (18xx or '&').
    """
    raw = unit_name.strip()
    if not raw:
        return "", f"unknown::{texture_id}", "Unknown", False, False

    is_duo = (1800 <= texture_id < 1900) or ("&" in raw) or ("\uFF06" in raw)
    if is_duo:
        norm = raw.casefold()
        return raw, f"duo::{norm}", "[Duo]", False, True

    match = PAREN_SUFFIX_RE.search(raw)
    suffix = match.group(1).strip() if match else ""
    suffix_lower = suffix.casefold()

    is_collab_suffix = any(marker in suffix_lower for marker in COLLAB_SUFFIX_MARKERS)
    if is_collab_suffix:
        base = raw
        return base, f"collab::{base.casefold()}", "[Colab]", True, False

    base = PAREN_SUFFIX_RE.sub("", raw).strip() if match else raw
    base_lower = base.casefold()

    if base_lower in known_collab_names or raw.casefold() in known_collab_names:
        return base, f"collab::{base_lower}", "[Colab]", True, False

    folder = preferred_folder_map.get(base_lower, sanitize_folder_name(base))
    return base, f"chara::{base_lower}", folder, False, False


def open_sqlite_readonly(db_path: Path) -> sqlite3.Connection:
    """Open master.db strictly read-only without creating -wal/-shm sidecar files."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")
    base_uri = resolved.as_uri()
    try:
        conn = sqlite3.connect(f"{base_uri}?mode=ro&immutable=1", uri=True)
    except sqlite3.OperationalError:
        conn = sqlite3.connect(f"{base_uri}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def load_master_db(
    db_path: Path,
    known_collab_names: set[str],
    preferred_folder_map: dict[str, str],
) -> tuple[dict[int, UnitRecord], list[dict[str, Any]]]:
    """Load and validate unit_data and unit_profile metadata from master.db."""
    conn = open_sqlite_readonly(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "unit_data" not in tables:
            raise RuntimeError("SQLite database is missing required table: unit_data")

        unit_cols = {row[1] for row in conn.execute("PRAGMA table_info(unit_data)")}
        required_unit_cols = {"unit_id", "rarity", "unit_name"}
        missing_unit_cols = required_unit_cols - unit_cols
        if missing_unit_cols:
            raise RuntimeError(
                f"unit_data is missing required columns: {sorted(missing_unit_cols)}"
            )

        has_jp_col = "unit_name_jp" in unit_cols
        has_orig_col = "original_unit_id" in unit_cols
        select_cols = [
            "unit_id",
            "rarity",
            "unit_name",
            "unit_name_jp" if has_jp_col else "'' AS unit_name_jp",
            "original_unit_id" if has_orig_col else "NULL AS original_unit_id",
        ]
        unit_rows = conn.execute(f"SELECT {', '.join(select_cols)} FROM unit_data").fetchall()

        profile_by_unit: dict[int, sqlite3.Row] = {}
        if "unit_profile" in tables:
            prof_cols = {row[1] for row in conn.execute("PRAGMA table_info(unit_profile)")}
            if {"unit_id", "unit_name"}.issubset(prof_cols):
                prof_jp = "unit_name_jp" if "unit_name_jp" in prof_cols else "'' AS unit_name_jp"
                for prow in conn.execute(
                    f"SELECT unit_id, unit_name, {prof_jp} FROM unit_profile"
                ).fetchall():
                    profile_by_unit[int(prow["unit_id"])] = prow
    finally:
        conn.close()

    by_texture: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for row in unit_rows:
        uid = int(row["unit_id"])
        by_texture[uid // 100].append(row)

    records: dict[int, UnitRecord] = {}
    all_profile_mismatches: list[dict[str, Any]] = []

    for texture_id, candidates in sorted(by_texture.items()):
        unit_ids = tuple(sorted({int(r["unit_id"]) for r in candidates}))
        orig_ids = tuple(
            sorted({int(r["original_unit_id"]) for r in candidates if r["original_unit_id"]})
        )
        names = sorted({str(r["unit_name"] or "").strip() for r in candidates if r["unit_name"]})
        jp_names = sorted(
            {str(r["unit_name_jp"] or "").strip() for r in candidates if r["unit_name_jp"]}
        )
        rarities = sorted({int(r["rarity"]) for r in candidates if r["rarity"] is not None})

        mismatches_for_tex: list[str] = []
        matched_profiles = 0
        for row in candidates:
            uid = int(row["unit_id"])
            prof = profile_by_unit.get(uid)
            if prof is not None:
                matched_profiles += 1
                en_diff = str(prof["unit_name"] or "").strip() != str(row["unit_name"] or "").strip()
                jp_diff = (
                    bool(row["unit_name_jp"])
                    and bool(prof["unit_name_jp"])
                    and str(prof["unit_name_jp"]).strip() != str(row["unit_name_jp"]).strip()
                )
                if en_diff or jp_diff:
                    desc = (
                        f"unit {uid}: unit_data=({row['unit_name']} / {row['unit_name_jp']}) "
                        f"vs unit_profile=({prof['unit_name']} / {prof['unit_name_jp']})"
                    )
                    mismatches_for_tex.append(desc)
                    all_profile_mismatches.append(
                        {
                            "texture_id": texture_id,
                            "unit_id": uid,
                            "unit_name": str(row["unit_name"] or ""),
                            "profile_unit_name": str(prof["unit_name"] or ""),
                            "unit_name_jp": str(row["unit_name_jp"] or ""),
                            "profile_unit_name_jp": str(prof["unit_name_jp"] or ""),
                        }
                    )

        if len(names) == 1 and len(rarities) == 1:
            mapping_status = "MAPPED"
            unit_name = names[0]
            unit_name_jp = jp_names[0] if len(jp_names) == 1 else " | ".join(jp_names)
            rarity = rarities[0]
            if rarity in (1, 2):
                target_style = STYLE_PINK
            elif rarity == 3:
                target_style = STYLE_GOLDEN
            else:
                target_style = f"UNSUPPORTED_RARITY_{rarity}"
        else:
            mapping_status = "AMBIGUOUS_METADATA"
            unit_name = names[0] if len(names) == 1 else " | ".join(names)
            unit_name_jp = jp_names[0] if len(jp_names) == 1 else " | ".join(jp_names)
            rarity = rarities[0] if len(rarities) == 1 else None
            target_style = STYLE_UNKNOWN

        if not profile_by_unit:
            profile_status = "PROFILE_TABLE_ABSENT"
        elif matched_profiles == len(unit_ids):
            profile_status = "PROFILE_MISMATCH" if mismatches_for_tex else "PROFILE_MATCHED"
        elif matched_profiles > 0:
            profile_status = "PROFILE_PARTIAL"
        else:
            profile_status = "PROFILE_MISSING"

        base_char, char_key, folder_name, is_collab, is_duo = resolve_character_identity(
            unit_name=unit_name,
            texture_id=texture_id,
            known_collab_names=known_collab_names,
            preferred_folder_map=preferred_folder_map,
        )

        records[texture_id] = UnitRecord(
            texture_id=texture_id,
            unit_ids=unit_ids,
            original_unit_ids=orig_ids,
            unit_name=unit_name,
            unit_name_jp=unit_name_jp,
            rarity=rarity,
            target_style=target_style,
            base_character=base_char,
            character_key=char_key,
            folder_name=folder_name,
            is_collab=is_collab,
            is_duo=is_duo,
            mapping_status=mapping_status,
            profile_status=profile_status,
            profile_mismatches=tuple(mismatches_for_tex),
        )

    return records, all_profile_mismatches


def scan_en_name_tree(
    en_root: Path,
    include_new_folder: bool = False,
) -> tuple[dict[int, list[AssetInfo]], set[int], dict[str, str], set[int]]:
    """Index existing EN Name assets under src/.../Other/Alpha/Name.

    Returns:
      - active_by_id: texture_id -> list[AssetInfo] in live release paths
      - excluded_ids: texture IDs found only in release-excluded dirs (e.g. New folder)
      - preferred_folder_map: lowercase character name -> normalized folder name
      - collab_texture_ids: texture IDs located under [Colab]
    """
    active_by_id: dict[int, list[AssetInfo]] = defaultdict(list)
    excluded_ids: set[int] = set()
    preferred_folder_map: dict[str, str] = {}
    collab_texture_ids: set[int] = set()

    if not en_root.exists():
        return active_by_id, excluded_ids, preferred_folder_map, collab_texture_ids

    crunchyroll_dir = en_root / "Crunchyroll"
    if crunchyroll_dir.is_dir():
        for child in sorted(crunchyroll_dir.iterdir()):
            if child.is_dir() and child.name.casefold() != "[colab]":
                normalized = sanitize_folder_name(child.name)
                preferred_folder_map[child.name.casefold()] = normalized

    for png_path in sorted(en_root.rglob("*.png")):
        texture_id = parse_texture_id(png_path.name)
        if texture_id is None:
            continue
        rel = png_path.relative_to(en_root)
        parts_lower = [p.casefold() for p in rel.parts[:-1]]
        in_excluded = any(part in EXCLUDED_RELEASE_DIRS for part in parts_lower)

        if "[colab]" in parts_lower:
            collab_texture_ids.add(texture_id)

        if in_excluded and not include_new_folder:
            excluded_ids.add(texture_id)
            continue

        top_dir = rel.parts[0] if len(rel.parts) > 1 else "root"
        top_lower = top_dir.casefold()
        if top_lower == "crunchyroll":
            provenance = "Crunchyroll"
        elif top_lower == "generated":
            provenance = "Generated"
        elif top_lower == "custom":
            provenance = "Custom"
        elif in_excluded:
            provenance = "ExcludedIncluded"
        else:
            provenance = "Root"

        folder_hint = rel.parts[1] if len(rel.parts) > 2 else top_dir
        width, height = read_png_dimensions(png_path)
        palette, pink_px, gold_px = classify_png_palette(png_path)
        info = AssetInfo(
            texture_id=texture_id,
            path=png_path,
            relative_path=rel.as_posix(),
            width=width,
            height=height,
            sha256=sha256_file(png_path),
            palette=palette,
            pink_pixels=pink_px,
            gold_pixels=gold_px,
            provenance=provenance,
            folder_hint=folder_hint,
            in_excluded_dir=in_excluded,
        )
        active_by_id[texture_id].append(info)

    return active_by_id, excluded_ids, preferred_folder_map, collab_texture_ids


def detect_known_collab_names(db_path: Path, collab_texture_ids: set[int]) -> set[str]:
    """Resolve character names for IDs already grouped inside Crunchyroll/[Colab]."""
    if not collab_texture_ids:
        return set()
    conn = open_sqlite_readonly(db_path)
    names: set[str] = set()
    try:
        rows = conn.execute("SELECT unit_id, unit_name FROM unit_data").fetchall()
        for row in rows:
            tex_id = int(row["unit_id"]) // 100
            if tex_id in collab_texture_ids and row["unit_name"]:
                raw = str(row["unit_name"]).strip()
                # Keep the full identity: adding the stripped base would incorrectly
                # classify the non-collab character (for example, Rin) as a collab.
                names.add(raw.casefold())
    finally:
        conn.close()
    return names


def _circular_mean_deg(angles_deg: Iterable[float]) -> float:
    sin_sum = 0.0
    cos_sum = 0.0
    count = 0
    for angle in angles_deg:
        rad = math.radians(angle)
        sin_sum += math.sin(rad)
        cos_sum += math.cos(rad)
        count += 1
    if count == 0:
        return 0.0
    return math.degrees(math.atan2(sin_sum / count, cos_sum / count)) % 360.0


def _hue_diff_deg(a: float, b: float) -> float:
    """Signed minimal angular difference (a - b) in [-180, 180)."""
    return (a - b + 180.0) % 360.0 - 180.0


def _sample_style_hsv(path: Path, style: str) -> tuple[list[float], list[float], list[float]]:
    """Sample HSV values of chromatic pixels belonging to PINK or GOLDEN."""
    hues: list[float] = []
    sats: list[float] = []
    vals: list[float] = []
    if not PIL_AVAILABLE:
        return hues, sats, vals
    with Image.open(path) as img:
        rgba = img.convert("RGBA")
        for red, green, blue, alpha in rgba.getdata():
            if alpha < 128:
                continue
            hue, sat, val = colorsys.rgb_to_hsv(red / 255.0, green / 255.0, blue / 255.0)
            if sat < 0.22 or val < 0.20:
                continue
            deg = hue * 360.0
            in_pink = deg >= 305.0 or deg <= 18.0
            in_gold = 18.0 <= deg <= 72.0
            if (style == STYLE_PINK and in_pink) or (style == STYLE_GOLDEN and in_gold):
                hues.append(deg)
                sats.append(sat)
                vals.append(val)
    return hues, sats, vals


def calibrate_recolor_profile(
    templates_by_char: dict[str, dict[str, list[AssetInfo]]],
) -> PaletteCalibration:
    """Calibrate Pink <-> Golden HSV centers from official same-character pairs."""
    if not PIL_AVAILABLE:
        return PaletteCalibration()

    pink_hues: list[float] = []
    pink_sats: list[float] = []
    pink_vals: list[float] = []
    gold_hues: list[float] = []
    gold_sats: list[float] = []
    gold_vals: list[float] = []
    pair_count = 0

    for style_map in templates_by_char.values():
        pink_assets = [a for a in style_map.get(STYLE_PINK, []) if a.provenance == "Crunchyroll"]
        gold_assets = [a for a in style_map.get(STYLE_GOLDEN, []) if a.provenance == "Crunchyroll"]
        if not pink_assets or not gold_assets:
            continue

        matched_pair: Optional[tuple[AssetInfo, AssetInfo]] = None
        for p_asset in pink_assets:
            for g_asset in gold_assets:
                if (p_asset.width, p_asset.height) == (g_asset.width, g_asset.height):
                    matched_pair = (p_asset, g_asset)
                    break
            if matched_pair:
                break
        if not matched_pair:
            continue

        ph, ps, pv = _sample_style_hsv(matched_pair[0].path, STYLE_PINK)
        gh, gs, gv = _sample_style_hsv(matched_pair[1].path, STYLE_GOLDEN)
        if ph and gh:
            pink_hues.extend(ph)
            pink_sats.extend(ps)
            pink_vals.extend(pv)
            gold_hues.extend(gh)
            gold_sats.extend(gs)
            gold_vals.extend(gv)
            pair_count += 1

    if pair_count == 0 or not pink_hues or not gold_hues:
        return PaletteCalibration()

    return PaletteCalibration(
        pink_hue=_circular_mean_deg(pink_hues),
        pink_sat=sum(pink_sats) / len(pink_sats),
        pink_val=sum(pink_vals) / len(pink_vals),
        gold_hue=_circular_mean_deg(gold_hues),
        gold_sat=sum(gold_sats) / len(gold_sats),
        gold_val=sum(gold_vals) / len(gold_vals),
        pair_count=pair_count,
    )


def recolor_png(
    src_path: Path,
    dst_path: Path,
    src_style: str,
    dst_style: str,
    calibration: PaletteCalibration,
) -> None:
    """Deterministically recolor a Pink <-> Golden nameplate while preserving alpha."""
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is required for --recolor. Install with: pip install Pillow")
    if {src_style, dst_style} != {STYLE_PINK, STYLE_GOLDEN}:
        raise ValueError(f"Unsupported recolor transition: {src_style} -> {dst_style}")

    if src_style == STYLE_PINK:
        src_h, src_s, src_v = calibration.pink_hue, calibration.pink_sat, calibration.pink_val
        dst_h, dst_s, dst_v = calibration.gold_hue, calibration.gold_sat, calibration.gold_val
    else:
        src_h, src_s, src_v = calibration.gold_hue, calibration.gold_sat, calibration.gold_val
        dst_h, dst_s, dst_v = calibration.pink_hue, calibration.pink_sat, calibration.pink_val

    sat_ratio = max(0.75, min(1.35, dst_s / max(src_s, 0.05)))
    val_ratio = max(0.85, min(1.15, dst_v / max(src_v, 0.05)))

    with Image.open(src_path) as img:
        rgba = img.convert("RGBA")
        pixels = list(rgba.getdata())
        recolored: list[tuple[int, int, int, int]] = []

        for red, green, blue, alpha in pixels:
            if alpha == 0:
                recolored.append((red, green, blue, alpha))
                continue

            hue, sat, val = colorsys.rgb_to_hsv(red / 255.0, green / 255.0, blue / 255.0)
            if sat < 0.14 or val < 0.18:
                recolored.append((red, green, blue, alpha))
                continue

            deg = hue * 360.0
            delta = _hue_diff_deg(deg, src_h)
            abs_delta = abs(delta)

            # Full transfer inside +-42 deg of source center, smooth feather up to +-65 deg.
            if abs_delta <= 42.0:
                weight = 1.0
            elif abs_delta < 65.0:
                weight = (65.0 - abs_delta) / 23.0
            else:
                recolored.append((red, green, blue, alpha))
                continue

            target_deg = (dst_h + delta * 0.65) % 360.0
            blended_deg = (deg + _hue_diff_deg(target_deg, deg) * weight) % 360.0
            new_sat = max(0.0, min(1.0, sat * (1.0 + (sat_ratio - 1.0) * weight)))
            new_val = max(0.0, min(1.0, val * (1.0 + (val_ratio - 1.0) * weight)))

            nr, ng, nb = colorsys.hsv_to_rgb(blended_deg / 360.0, new_sat, new_val)
            recolored.append((int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)), alpha))

        out = Image.new("RGBA", rgba.size)
        out.putdata(recolored)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst_path, format="PNG")


def render_draft_png(
    text: str,
    width: int,
    height: int,
    style: str,
    font_path: Path,
    dst_path: Path,
) -> None:
    """Render a styled draft nameplate PNG matching JP canvas dimensions."""
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is required for --render-drafts. Install with: pip install Pillow")
    if not font_path.is_file():
        raise FileNotFoundError(f"Font file not found: {font_path}")

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    max_w = int(width * 0.88)
    max_h = int(height * 0.68)
    font_size = max(14, int(height * 0.52))
    font = ImageFont.truetype(str(font_path), font_size)

    while font_size > 12:
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=4)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= max_w and th <= max_h:
            break
        font_size -= 2
        font = ImageFont.truetype(str(font_path), font_size)

    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=4)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pos_x = (width - tw) / 2.0 - bbox[0]
    pos_y = (height - th) / 2.0 - bbox[1]

    if style == STYLE_PINK:
        fill_color = (255, 138, 185, 255)
        stroke_color = (145, 32, 82, 255)
    else:
        fill_color = (255, 214, 92, 255)
        stroke_color = (140, 88, 12, 255)

    # Soft drop shadow
    draw.text(
        (pos_x + 2, pos_y + 3),
        text,
        font=font,
        fill=(0, 0, 0, 140),
        stroke_width=4,
        stroke_fill=(0, 0, 0, 140),
    )
    # Main glyph + outline
    draw.text(
        (pos_x, pos_y),
        text,
        font=font,
        fill=fill_color,
        stroke_width=4,
        stroke_fill=stroke_color,
    )

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst_path, format="PNG")


def pick_best_template(
    candidates: list[AssetInfo],
    expected_size: tuple[int, int],
) -> tuple[Optional[AssetInfo], Optional[AssetInfo]]:
    """Select the highest-priority EN template matching dimensions, plus any mismatched fallback.

    Priority order: Crunchyroll > Custom > Root > Generated.
    Returns (exact_dim_template, dimension_mismatch_template).
    """
    priority = {"Crunchyroll": 0, "Custom": 1, "Root": 2, "Generated": 3, "ExcludedIncluded": 4}
    ordered = sorted(candidates, key=lambda a: (priority.get(a.provenance, 9), a.texture_id))
    for asset in ordered:
        if (asset.width, asset.height) == expected_size:
            return asset, None
    return None, (ordered[0] if ordered else None)


def build_template_index(
    active_by_id: dict[int, list[AssetInfo]],
    db_records: dict[int, UnitRecord],
) -> dict[str, dict[str, list[AssetInfo]]]:
    """Index existing EN assets by (character_key -> style -> [AssetInfo])."""
    index: dict[str, dict[str, list[AssetInfo]]] = defaultdict(lambda: defaultdict(list))
    for tex_id, assets in active_by_id.items():
        record = db_records.get(tex_id)
        if record is None or record.mapping_status != "MAPPED":
            continue
        for asset in assets:
            style = record.target_style
            if style not in (STYLE_PINK, STYLE_GOLDEN):
                style = asset.palette if asset.palette in (STYLE_PINK, STYLE_GOLDEN) else STYLE_UNKNOWN
            if style in (STYLE_PINK, STYLE_GOLDEN):
                index[record.character_key][style].append(asset)
    return index


def _rel_url(target: Optional[Path], base_dir: Path) -> str:
    if target is None or not target.exists():
        return ""
    try:
        rel = os.path.relpath(target.resolve(), base_dir.resolve())
        return Path(rel).as_posix()
    except ValueError:
        return target.resolve().as_uri()


def write_reports(
    decisions: list[TriageDecision],
    work_dir: Path,
    profile_mismatches: list[dict[str, Any]],
    calibration: PaletteCalibration,
    apply_changes: bool,
    jp_hash_groups: dict[str, list[int]],
) -> dict[str, Path]:
    """Write manifest.csv, missing_masters.csv, special_style_review.csv, coverage MD, and gallery.html."""
    reports_dir = work_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = reports_dir / "manifest.csv"
    missing_path = reports_dir / "missing_masters.csv"
    special_path = reports_dir / "special_style_review.csv"
    coverage_path = reports_dir / "name_coverage_report.md"
    gallery_path = reports_dir / "gallery.html"

    # 1. Full manifest.csv
    manifest_fields = [
        "texture_id",
        "filename",
        "bucket",
        "unit_name",
        "unit_name_jp",
        "base_character",
        "folder_name",
        "rarity",
        "target_style",
        "jp_dimensions",
        "jp_palette",
        "jp_sha256",
        "identical_jp_ids",
        "mapping_status",
        "profile_status",
        "source_en_path",
        "source_en_style",
        "output_path",
        "applied",
        "recolored",
        "draft_rendered",
        "in_new_folder",
        "reason",
    ]
    with manifest_path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=manifest_fields)
        writer.writeheader()
        for dec in decisions:
            siblings = [str(i) for i in jp_hash_groups.get(dec.jp_sha256, []) if i != dec.texture_id]
            writer.writerow(
                {
                    "texture_id": dec.texture_id,
                    "filename": dec.filename,
                    "bucket": dec.bucket,
                    "unit_name": dec.unit_name,
                    "unit_name_jp": dec.unit_name_jp,
                    "base_character": dec.base_character,
                    "folder_name": dec.folder_name,
                    "rarity": "" if dec.rarity is None else dec.rarity,
                    "target_style": dec.target_style,
                    "jp_dimensions": dec.jp_dimensions,
                    "jp_palette": dec.jp_palette,
                    "jp_sha256": dec.jp_sha256,
                    "identical_jp_ids": ";".join(siblings),
                    "mapping_status": dec.mapping_status,
                    "profile_status": dec.profile_status,
                    "source_en_path": str(dec.source_en_path) if dec.source_en_path else "",
                    "source_en_style": dec.source_en_style,
                    "output_path": str(dec.output_path) if dec.output_path else "",
                    "applied": dec.applied,
                    "recolored": dec.recolored,
                    "draft_rendered": dec.draft_rendered,
                    "in_new_folder": dec.in_new_folder,
                    "reason": dec.reason,
                }
            )

    # 2. Grouped missing_masters.csv (Master-Once worklist)
    grouped_missing: dict[tuple[str, str, str, str], list[TriageDecision]] = defaultdict(list)
    for dec in decisions:
        if dec.bucket == BUCKET_MISSING_MASTER:
            key = (dec.folder_name, dec.base_character or dec.unit_name, dec.target_style, dec.jp_dimensions)
            grouped_missing[key].append(dec)

    with missing_path.open("w", newline="", encoding="utf-8-sig") as stream:
        fields = [
            "folder_name",
            "base_character",
            "sample_unit_name_jp",
            "target_style",
            "jp_dimensions",
            "alt_count",
            "texture_ids",
            "sample_filename",
            "draft_rendered",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for (folder, char_name, style, dims), group in sorted(
            grouped_missing.items(), key=lambda item: (-len(item[1]), item[0][0], item[0][1])
        ):
            writer.writerow(
                {
                    "folder_name": folder,
                    "base_character": char_name,
                    "sample_unit_name_jp": group[0].unit_name_jp,
                    "target_style": style,
                    "jp_dimensions": dims,
                    "alt_count": len(group),
                    "texture_ids": ";".join(str(d.texture_id) for d in group),
                    "sample_filename": group[0].filename,
                    "draft_rendered": any(d.draft_rendered for d in group),
                }
            )

    # 3. special_style_review.csv
    special_items = [d for d in decisions if d.bucket == BUCKET_SPECIAL_STYLE]
    with special_path.open("w", newline="", encoding="utf-8-sig") as stream:
        fields = [
            "texture_id",
            "filename",
            "unit_name",
            "unit_name_jp",
            "folder_name",
            "target_style",
            "jp_dimensions",
            "jp_palette",
            "source_en_path",
            "reason",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for dec in special_items:
            writer.writerow(
                {
                    "texture_id": dec.texture_id,
                    "filename": dec.filename,
                    "unit_name": dec.unit_name,
                    "unit_name_jp": dec.unit_name_jp,
                    "folder_name": dec.folder_name,
                    "target_style": dec.target_style,
                    "jp_dimensions": dec.jp_dimensions,
                    "jp_palette": dec.jp_palette,
                    "source_en_path": str(dec.source_en_path) if dec.source_en_path else "",
                    "reason": dec.reason,
                }
            )

    # 4. name_coverage_report.md
    counts = Counter(d.bucket for d in decisions)
    applied_count = sum(1 for d in decisions if d.applied)
    recolored_count = sum(1 for d in decisions if d.recolored)
    draft_count = sum(1 for d in decisions if d.draft_rendered)
    new_folder_count = sum(1 for d in decisions if d.in_new_folder)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "# Name Texture Localization Coverage Report",
        "",
        f"- Generated: `{timestamp}`",
        f"- Mode: `{'APPLY' if apply_changes else 'DRY-RUN'}`",
        f"- Pillow available: `{PIL_AVAILABLE}`",
        f"- Total JP datamined textures scanned: **{len(decisions)}**",
        f"- Recolor calibration pairs (official Crunchyroll Pink/Golden): **{calibration.pair_count}**",
        "",
        "## Triage Summary",
        "",
        "| Bucket | Count | Action / Destination |",
        "|---|---:|---|",
        f"| `{BUCKET_EXISTING}` | {counts[BUCKET_EXISTING]} | Preserved untouched in active EN Name tree |",
        f"| `{BUCKET_EXACT_MATCH}` | {counts[BUCKET_EXACT_MATCH]} | Byte-for-byte copy to `Generated/<Character>/` ({applied_count} written) |",
        f"| `{BUCKET_NEEDS_RECOLOR}` | {counts[BUCKET_NEEDS_RECOLOR]} | Staged to `_work/name_localization/Needs_Review_Recolored/` ({recolored_count} generated) |",
        f"| `{BUCKET_MISSING_MASTER}` | {counts[BUCKET_MISSING_MASTER]} | Grouped into `missing_masters.csv` ({len(grouped_missing)} unique masters; {draft_count} drafts rendered) |",
        f"| `{BUCKET_SPECIAL_STYLE}` | {counts[BUCKET_SPECIAL_STYLE]} | Logged in `special_style_review.csv` (dimension, palette, or metadata review) |",
        "",
        "## Notes",
        "",
        f"- `New folder/` parity: **{new_folder_count}** datamined IDs have files in `Name/New folder/`, which is excluded from release builds by `.github/workflows/release.yml` (`-xr!New folder`).",
        f"- Calibrated HSV centers: PINK=({calibration.pink_hue:.1f} deg, S={calibration.pink_sat:.2f}, V={calibration.pink_val:.2f}); GOLDEN=({calibration.gold_hue:.1f} deg, S={calibration.gold_sat:.2f}, V={calibration.gold_val:.2f}).",
        "",
        "## unit_profile Cross-Check Mismatches",
        "",
    ]
    if profile_mismatches:
        for item in profile_mismatches:
            lines.append(
                f"- Texture `{item['texture_id']}` (unit `{item['unit_id']}`): "
                f"`unit_data` = `{item['unit_name']}` / `{item['unit_name_jp']}`; "
                f"`unit_profile` = `{item['profile_unit_name']}` / `{item['profile_unit_name_jp']}`"
            )
    else:
        lines.append("- None.")

    lines.extend(
        [
            "",
            "## Next Steps",
            "",
            "1. Open `gallery.html` in a browser to review exact matches, staged recolors, and drafts side by side.",
            "2. Run with `--apply` to write verified `EXACT_MATCH` files into `src/BepInEx/Translation/en/Other/Alpha/Name/Generated/`.",
            "3. Inspect `_work/name_localization/Needs_Review_Recolored/` and remove any file you do not approve, then run `promote --apply` to move approved files into `Custom/` and fan them out to matching alts in `Generated/`.",
            "4. Use `missing_masters.csv` to create one master PNG per missing character/style, then re-run `promote --apply` or `run --apply`.",
            "",
        ]
    )
    coverage_path.write_text("\n".join(lines), encoding="utf-8")

    # 5. Offline visual gallery.html
    cards_html: list[str] = []
    for dec in decisions:
        jp_src = _rel_url(dec.jp_path, reports_dir)
        preview_target = dec.output_path if (dec.output_path and dec.output_path.exists()) else dec.source_en_path
        en_src = _rel_url(preview_target, reports_dir)
        en_label = "Staged / Output" if (dec.output_path and dec.output_path.exists()) else "EN Reference"
        search_text = f"{dec.texture_id} {dec.unit_name} {dec.base_character} {dec.folder_name} {dec.bucket}".lower()

        en_img_html = (
            f'<img src="{html.escape(en_src)}" alt="EN preview" loading="lazy">'
            if en_src
            else '<div class="empty">No EN asset yet</div>'
        )
        cards_html.append(
            f"""
            <article class="card" data-bucket="{html.escape(dec.bucket)}" data-search="{html.escape(search_text)}">
              <header>
                <span class="badge {html.escape(dec.bucket)}">{html.escape(dec.bucket)}</span>
                <strong>{dec.texture_id}</strong> &mdash; {html.escape(dec.unit_name or "(Unmapped)")}
              </header>
              <div class="meta">
                Folder: <code>{html.escape(dec.folder_name)}</code> |
                Style: <code>{html.escape(dec.target_style)}</code> |
                Size: <code>{html.escape(dec.jp_dimensions)}</code>
              </div>
              <div class="compare">
                <figure>
                  <figcaption>JP Datamine</figcaption>
                  <div class="checker"><img src="{html.escape(jp_src)}" alt="JP source" loading="lazy"></div>
                </figure>
                <figure>
                  <figcaption>{html.escape(en_label)}</figcaption>
                  <div class="checker">{en_img_html}</div>
                </figure>
              </div>
              <p class="reason">{html.escape(dec.reason)}</p>
            </article>
            """
        )

    gallery_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PriconneRe-TL Name Texture Review Gallery</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 20px; background: #14161a; color: #e8ecf2; }}
  h1 {{ margin-top: 0; font-size: 1.4rem; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; align-items: center; }}
  .toolbar button {{ background: #262b35; color: #e8ecf2; border: 1px solid #3c4454; border-radius: 6px; padding: 6px 12px; cursor: pointer; }}
  .toolbar button.active {{ background: #3b82f6; border-color: #60a5fa; color: #fff; }}
  .toolbar input {{ background: #1d2129; color: #e8ecf2; border: 1px solid #3c4454; border-radius: 6px; padding: 6px 10px; min-width: 240px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(460px, 1fr)); gap: 14px; }}
  .card {{ background: #1d2129; border: 1px solid #2e3440; border-radius: 8px; padding: 12px; }}
  .card.hidden {{ display: none; }}
  .meta {{ font-size: 0.85rem; color: #aab4c4; margin: 6px 0 10px; }}
  .compare {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }}
  figure {{ margin: 0; }}
  figcaption {{ font-size: 0.78rem; color: #94a3b8; margin-bottom: 4px; }}
  .checker {{ min-height: 76px; display: flex; align-items: center; justify-content: center; border-radius: 6px; padding: 6px;
    background-image: linear-gradient(45deg, #2a2f3a 25%, transparent 25%), linear-gradient(-45deg, #2a2f3a 25%, transparent 25%),
      linear-gradient(45deg, transparent 75%, #2a2f3a 75%), linear-gradient(-45deg, transparent 75%, #2a2f3a 75%);
    background-size: 16px 16px; background-position: 0 0, 0 8px, 8px -8px, -8px 0; background-color: #20242d; }}
  .checker img {{ max-width: 100%; height: auto; image-rendering: auto; }}
  .empty {{ color: #64748b; font-size: 0.85rem; }}
  .reason {{ font-size: 0.82rem; color: #cbd5e1; margin: 8px 0 0; }}
  .badge {{ display: inline-block; padding: 2px 7px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; margin-right: 6px; }}
  .EXISTING {{ background: #1e3a5f; color: #93c5fd; }}
  .EXACT_MATCH {{ background: #14532d; color: #86efac; }}
  .NEEDS_RECOLOR {{ background: #713f12; color: #fde047; }}
  .MISSING_MASTER {{ background: #4c1d95; color: #d8b4fe; }}
  .SPECIAL_STYLE_REVIEW {{ background: #7f1d1d; color: #fca5a5; }}
</style>
</head>
<body>
  <h1>PriconneRe-TL Name Texture Review Gallery ({len(decisions)} JP IDs)</h1>
  <div class="toolbar">
    <button class="active" data-filter="ALL">All ({len(decisions)})</button>
    <button data-filter="EXACT_MATCH">Exact Match ({counts[BUCKET_EXACT_MATCH]})</button>
    <button data-filter="NEEDS_RECOLOR">Needs Recolor ({counts[BUCKET_NEEDS_RECOLOR]})</button>
    <button data-filter="MISSING_MASTER">Missing Master ({counts[BUCKET_MISSING_MASTER]})</button>
    <button data-filter="SPECIAL_STYLE_REVIEW">Special Review ({counts[BUCKET_SPECIAL_STYLE]})</button>
    <button data-filter="EXISTING">Existing ({counts[BUCKET_EXISTING]})</button>
    <input id="search" type="search" placeholder="Filter by ID, character, or folder...">
  </div>
  <main class="grid" id="grid">
    {''.join(cards_html)}
  </main>
<script>
  let activeFilter = 'ALL';
  const buttons = document.querySelectorAll('.toolbar button');
  const searchInput = document.getElementById('search');
  const cards = document.querySelectorAll('.card');
  function applyFilters() {{
    const q = searchInput.value.trim().toLowerCase();
    cards.forEach(card => {{
      const matchBucket = activeFilter === 'ALL' || card.dataset.bucket === activeFilter;
      const matchSearch = !q || card.dataset.search.includes(q);
      card.classList.toggle('hidden', !(matchBucket && matchSearch));
    }});
  }}
  buttons.forEach(btn => btn.addEventListener('click', () => {{
    buttons.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    activeFilter = btn.dataset.filter;
    applyFilters();
  }}));
  searchInput.addEventListener('input', applyFilters);
</script>
</body>
</html>
"""
    gallery_path.write_text(gallery_html, encoding="utf-8")

    return {
        "manifest": manifest_path,
        "missing_masters": missing_path,
        "special_review": special_path,
        "coverage_report": coverage_path,
        "gallery": gallery_path,
    }


def run_pipeline(
    repo_root: Path,
    master_db: Path,
    jp_dir: Path,
    en_root: Optional[Path] = None,
    work_dir: Optional[Path] = None,
    apply_changes: bool = False,
    recolor: bool = False,
    render_drafts: bool = False,
    font_path: Optional[Path] = None,
    include_new_folder: bool = False,
    strict_palette: bool = False,
) -> tuple[list[TriageDecision], dict[str, Path]]:
    """Run full audit, exact-match cloning, optional recolor/draft staging, and reporting."""
    en_dir = en_root or (repo_root / "src/BepInEx/Translation/en/Other/Alpha/Name")
    staging_dir = work_dir or (repo_root / "_work/name_localization")
    generated_root = en_dir / "Generated"
    recolor_root = staging_dir / "Needs_Review_Recolored"
    draft_root = staging_dir / "Draft_Rendered"

    if not jp_dir.is_dir():
        raise FileNotFoundError(f"JP datamine directory not found: {jp_dir}")

    if recolor and not PIL_AVAILABLE:
        raise RuntimeError("--recolor requires Pillow. Install with: pip install Pillow")
    if render_drafts:
        if not PIL_AVAILABLE:
            raise RuntimeError("--render-drafts requires Pillow. Install with: pip install Pillow")
        if font_path is None or not font_path.is_file():
            raise FileNotFoundError("--render-drafts requires a valid --font <.ttf/.otf> file.")

    active_by_id, excluded_ids, preferred_folder_map, collab_texture_ids = scan_en_name_tree(
        en_root=en_dir,
        include_new_folder=include_new_folder,
    )
    known_collab_names = detect_known_collab_names(master_db, collab_texture_ids)
    db_records, profile_mismatches = load_master_db(
        db_path=master_db,
        known_collab_names=known_collab_names,
        preferred_folder_map=preferred_folder_map,
    )
    templates_by_char = build_template_index(active_by_id, db_records)
    calibration = calibrate_recolor_profile(templates_by_char)

    jp_files: list[tuple[int, Path]] = []
    for path in sorted(jp_dir.iterdir()):
        if not path.is_file():
            continue
        tex_id = parse_texture_id(path.name)
        if tex_id is not None:
            jp_files.append((tex_id, path))

    jp_hash_groups: dict[str, list[int]] = defaultdict(list)
    jp_meta_cache: dict[int, tuple[int, int, str, str]] = {}
    for tex_id, jp_path in jp_files:
        w, h = read_png_dimensions(jp_path)
        digest = sha256_file(jp_path)
        pal, _, _ = classify_png_palette(jp_path)
        jp_hash_groups[digest].append(tex_id)
        jp_meta_cache[tex_id] = (w, h, digest, pal)

    decisions: list[TriageDecision] = []

    for tex_id, jp_path in jp_files:
        jp_w, jp_h, jp_sha, jp_pal = jp_meta_cache[tex_id]
        jp_dims = f"{jp_w}x{jp_h}"
        record = db_records.get(tex_id)
        in_new_folder = tex_id in excluded_ids

        if record is None:
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name="",
                    unit_name_jp="",
                    base_character="",
                    folder_name="Unknown",
                    rarity=None,
                    target_style=STYLE_UNKNOWN,
                    mapping_status="NO_METADATA",
                    profile_status="NOT_CHECKED",
                    bucket=BUCKET_SPECIAL_STYLE,
                    reason="Texture ID not found in master.db unit_data.",
                    in_new_folder=in_new_folder,
                )
            )
            continue

        existing_assets = active_by_id.get(tex_id, [])
        if existing_assets:
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_EXISTING,
                    reason=f"Already present in active EN tree ({existing_assets[0].relative_path}).",
                    source_en_path=existing_assets[0].path,
                    source_en_style=existing_assets[0].palette,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if record.mapping_status != "MAPPED" or record.target_style not in (STYLE_PINK, STYLE_GOLDEN):
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_SPECIAL_STYLE,
                    reason=f"Ambiguous metadata or unsupported rarity ({record.mapping_status}, {record.target_style}).",
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if strict_palette and PIL_AVAILABLE and jp_pal not in (STYLE_UNKNOWN, record.target_style):
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_SPECIAL_STYLE,
                    reason=f"JP palette ({jp_pal}) does not match expected rarity style ({record.target_style}).",
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        char_templates = templates_by_char.get(record.character_key, {})
        same_style_candidates = char_templates.get(record.target_style, [])
        opposite_style = STYLE_GOLDEN if record.target_style == STYLE_PINK else STYLE_PINK
        opp_style_candidates = char_templates.get(opposite_style, [])

        exact_tpl, exact_dim_mismatch = pick_best_template(same_style_candidates, (jp_w, jp_h))
        if exact_tpl is not None:
            dest_path = generated_root / record.folder_name / jp_path.name
            applied = False
            if apply_changes:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(exact_tpl.path, dest_path)
                if sha256_file(dest_path) != exact_tpl.sha256:
                    raise RuntimeError(f"SHA-256 verification failed after copy: {dest_path}")
                applied = True
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_EXACT_MATCH,
                    reason=f"Exact ({record.base_character}, {record.target_style}, {jp_dims}) match from {exact_tpl.relative_path}.",
                    source_en_path=exact_tpl.path,
                    source_en_style=record.target_style,
                    output_path=dest_path,
                    applied=applied,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if exact_dim_mismatch is not None:
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_SPECIAL_STYLE,
                    reason=(
                        f"Dimension mismatch: JP is {jp_dims} but EN template "
                        f"({exact_dim_mismatch.relative_path}) is "
                        f"{exact_dim_mismatch.width}x{exact_dim_mismatch.height}."
                    ),
                    source_en_path=exact_dim_mismatch.path,
                    source_en_style=record.target_style,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        opp_tpl, opp_dim_mismatch = pick_best_template(opp_style_candidates, (jp_w, jp_h))
        if opp_tpl is not None:
            staged_path = recolor_root / record.folder_name / jp_path.name
            did_recolor = False
            if recolor:
                recolor_png(
                    src_path=opp_tpl.path,
                    dst_path=staged_path,
                    src_style=opposite_style,
                    dst_style=record.target_style,
                    calibration=calibration,
                )
                did_recolor = True
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_NEEDS_RECOLOR,
                    reason=(
                        f"Only opposite style ({opposite_style}) exists in EN "
                        f"({opp_tpl.relative_path}); requires {record.target_style} recolor review."
                    ),
                    source_en_path=opp_tpl.path,
                    source_en_style=opposite_style,
                    output_path=staged_path,
                    recolored=did_recolor,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if opp_dim_mismatch is not None:
            decisions.append(
                TriageDecision(
                    texture_id=tex_id,
                    filename=jp_path.name,
                    jp_path=jp_path,
                    jp_dimensions=jp_dims,
                    jp_palette=jp_pal,
                    jp_sha256=jp_sha,
                    unit_name=record.unit_name,
                    unit_name_jp=record.unit_name_jp,
                    base_character=record.base_character,
                    folder_name=record.folder_name,
                    rarity=record.rarity,
                    target_style=record.target_style,
                    mapping_status=record.mapping_status,
                    profile_status=record.profile_status,
                    bucket=BUCKET_SPECIAL_STYLE,
                    reason=(
                        f"Dimension mismatch on opposite-style template: JP is {jp_dims} "
                        f"but EN ({opp_dim_mismatch.relative_path}) is "
                        f"{opp_dim_mismatch.width}x{opp_dim_mismatch.height}."
                    ),
                    source_en_path=opp_dim_mismatch.path,
                    source_en_style=opposite_style,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        # Neither PINK nor GOLDEN exists for this character in EN.
        draft_path = draft_root / record.folder_name / jp_path.name
        did_draft = False
        if render_drafts and font_path is not None:
            render_draft_png(
                text=record.base_character or record.unit_name,
                width=jp_w,
                height=jp_h,
                style=record.target_style,
                font_path=font_path,
                dst_path=draft_path,
            )
            did_draft = True

        decisions.append(
            TriageDecision(
                texture_id=tex_id,
                filename=jp_path.name,
                jp_path=jp_path,
                jp_dimensions=jp_dims,
                jp_palette=jp_pal,
                jp_sha256=jp_sha,
                unit_name=record.unit_name,
                unit_name_jp=record.unit_name_jp,
                base_character=record.base_character,
                folder_name=record.folder_name,
                rarity=record.rarity,
                target_style=record.target_style,
                mapping_status=record.mapping_status,
                profile_status=record.profile_status,
                bucket=BUCKET_MISSING_MASTER,
                reason="No EN template exists for this character in either style.",
                output_path=draft_path if did_draft else None,
                draft_rendered=did_draft,
                is_collab=record.is_collab,
                is_duo=record.is_duo,
                in_new_folder=in_new_folder,
            )
        )

    reports = write_reports(
        decisions=decisions,
        work_dir=staging_dir,
        profile_mismatches=profile_mismatches,
        calibration=calibration,
        apply_changes=apply_changes,
        jp_hash_groups=jp_hash_groups,
    )
    return decisions, reports


def promote_staged_assets(
    repo_root: Path,
    master_db: Path,
    from_dirs: list[Path],
    jp_dir: Optional[Path] = None,
    en_root: Optional[Path] = None,
    apply_changes: bool = False,
    fan_out: bool = True,
    move_files: bool = False,
) -> dict[str, list[tuple[Path, Path]]]:
    """Promote approved staged PNGs into Custom/<Character>/ and optionally fan out alts."""
    en_dir = en_root or (repo_root / "src/BepInEx/Translation/en/Other/Alpha/Name")
    custom_root = en_dir / "Custom"
    generated_root = en_dir / "Generated"

    active_by_id, _, preferred_folder_map, collab_texture_ids = scan_en_name_tree(en_dir)
    known_collab_names = detect_known_collab_names(master_db, collab_texture_ids)
    db_records, _ = load_master_db(master_db, known_collab_names, preferred_folder_map)

    jp_dims_by_id: dict[int, tuple[int, int]] = {}
    if jp_dir is not None and jp_dir.is_dir():
        for jp_path in jp_dir.iterdir():
            if jp_path.is_file():
                tid = parse_texture_id(jp_path.name)
                if tid is not None:
                    jp_dims_by_id[tid] = read_png_dimensions(jp_path)

    promoted: list[tuple[Path, Path]] = []
    fanned_out: list[tuple[Path, Path]] = []
    skipped: list[tuple[Path, Path]] = []

    claimed_ids = set(active_by_id.keys())
    promoted_masters: list[tuple[UnitRecord, Path, tuple[int, int]]] = []

    for src_dir in from_dirs:
        if not src_dir.exists():
            continue
        for png_path in sorted(src_dir.rglob("*.png")):
            tex_id = parse_texture_id(png_path.name)
            if tex_id is None:
                continue
            record = db_records.get(tex_id)
            if record is None or record.mapping_status != "MAPPED":
                skipped.append((png_path, png_path))
                continue
            if tex_id in claimed_ids:
                skipped.append((png_path, active_by_id[tex_id][0].path if tex_id in active_by_id else png_path))
                continue

            dest_path = custom_root / record.folder_name / png_path.name
            dims = read_png_dimensions(png_path)
            if apply_changes:
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                if move_files:
                    shutil.move(str(png_path), str(dest_path))
                else:
                    shutil.copy2(png_path, dest_path)

            claimed_ids.add(tex_id)
            promoted.append((png_path, dest_path))
            promoted_masters.append((record, dest_path if apply_changes else png_path, dims))

    if fan_out and jp_dims_by_id:
        for master_rec, master_path, master_dims in promoted_masters:
            for alt_id, alt_dims in sorted(jp_dims_by_id.items()):
                if alt_id in claimed_ids:
                    continue
                alt_rec = db_records.get(alt_id)
                if alt_rec is None or alt_rec.mapping_status != "MAPPED":
                    continue
                if (
                    alt_rec.character_key == master_rec.character_key
                    and alt_rec.target_style == master_rec.target_style
                    and alt_dims == master_dims
                ):
                    alt_dest = generated_root / alt_rec.folder_name / f"chara_name_{alt_id}.png"
                    if apply_changes:
                        alt_dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(master_path, alt_dest)
                    claimed_ids.add(alt_id)
                    fanned_out.append((master_path, alt_dest))

    return {"promoted": promoted, "fanned_out": fanned_out, "skipped": skipped}


def organize_custom_root(
    repo_root: Path,
    master_db: Path,
    en_root: Optional[Path] = None,
    apply_changes: bool = False,
) -> list[tuple[Path, Path]]:
    """Move loose chara_name_*.png files in root Name/ into Custom/<Character>/."""
    en_dir = en_root or (repo_root / "src/BepInEx/Translation/en/Other/Alpha/Name")
    custom_root = en_dir / "Custom"
    if not en_dir.is_dir():
        return []

    _, _, preferred_folder_map, collab_texture_ids = scan_en_name_tree(en_dir)
    known_collab_names = detect_known_collab_names(master_db, collab_texture_ids)
    db_records, _ = load_master_db(master_db, known_collab_names, preferred_folder_map)

    moves: list[tuple[Path, Path]] = []
    for png_path in sorted(en_dir.iterdir()):
        if not png_path.is_file():
            continue
        tex_id = parse_texture_id(png_path.name)
        if tex_id is None:
            continue
        record = db_records.get(tex_id)
        folder = record.folder_name if (record and record.folder_name) else "Unmapped"
        dest_path = custom_root / folder / png_path.name
        if dest_path.exists():
            continue
        if apply_changes:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(png_path), str(dest_path))
        moves.append((png_path, dest_path))

    return moves


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Automated Name texture localization pipeline for PriconneRe-TL."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser(
        "run",
        help="Audit JP textures against master.db, generate reports, and clone exact matches.",
    )
    run_p.add_argument("--repo-root", type=Path, default=Path("."), help="Path to PriconneRe-TL root.")
    run_p.add_argument("--master-db", type=Path, required=True, help="Path to Kyouka-Reference master.db.")
    run_p.add_argument("--jp-dir", type=Path, required=True, help="Path to Misora-Reference/Datamine/name.")
    run_p.add_argument("--en-root", type=Path, default=None, help="Override path to Other/Alpha/Name.")
    run_p.add_argument("--work-dir", type=Path, default=None, help="Override path to _work/name_localization.")
    run_p.add_argument(
        "--apply",
        action="store_true",
        help="Write EXACT_MATCH clones into Generated/<Character>/. Without this flag, runs in dry-run mode.",
    )
    run_p.add_argument(
        "--recolor",
        action="store_true",
        help="Generate calibrated Pink <-> Golden recolors into _work/name_localization/Needs_Review_Recolored/.",
    )
    run_p.add_argument(
        "--render-drafts",
        action="store_true",
        help="Render draft EN PNGs for missing characters into _work/name_localization/Draft_Rendered/.",
    )
    run_p.add_argument("--font", type=Path, default=None, help="Path to .ttf/.otf font for --render-drafts.")
    run_p.add_argument(
        "--include-new-folder",
        action="store_true",
        help="Include Name/New folder/ as active EN templates (excluded by default to match release.yml).",
    )
    run_p.add_argument(
        "--strict-palette",
        action="store_true",
        help="Route JP textures whose detected palette differs from master.db rarity to special review.",
    )

    promo_p = sub.add_parser(
        "promote",
        help="Promote approved staged PNGs into Custom/<Character>/ and fan out to matching alts.",
    )
    promo_p.add_argument("--repo-root", type=Path, default=Path("."), help="Path to PriconneRe-TL root.")
    promo_p.add_argument("--master-db", type=Path, required=True, help="Path to Kyouka-Reference master.db.")
    promo_p.add_argument(
        "--from-dir",
        type=Path,
        action="append",
        default=[],
        help="Staged folder(s) containing approved PNGs. Defaults to Needs_Review_Recolored and Draft_Rendered.",
    )
    promo_p.add_argument(
        "--jp-dir",
        type=Path,
        default=None,
        help="Path to Misora-Reference/Datamine/name (enables alt fan-out into Generated/).",
    )
    promo_p.add_argument("--en-root", type=Path, default=None, help="Override path to Other/Alpha/Name.")
    promo_p.add_argument("--work-dir", type=Path, default=None, help="Override path to _work/name_localization.")
    promo_p.add_argument("--apply", action="store_true", help="Write files to Custom/ and Generated/.")
    promo_p.add_argument("--no-fan-out", action="store_true", help="Do not clone promoted masters to matching alts.")
    promo_p.add_argument("--move", action="store_true", help="Move promoted files out of staging instead of copying.")

    org_p = sub.add_parser(
        "organize-custom",
        help="Move loose chara_name_*.png files from root Name/ into Custom/<Character>/.",
    )
    org_p.add_argument("--repo-root", type=Path, default=Path("."), help="Path to PriconneRe-TL root.")
    org_p.add_argument("--master-db", type=Path, required=True, help="Path to Kyouka-Reference master.db.")
    org_p.add_argument("--en-root", type=Path, default=None, help="Override path to Other/Alpha/Name.")
    org_p.add_argument("--apply", action="store_true", help="Execute file moves (dry-run by default).")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        decisions, reports = run_pipeline(
            repo_root=args.repo_root,
            master_db=args.master_db,
            jp_dir=args.jp_dir,
            en_root=args.en_root,
            work_dir=args.work_dir,
            apply_changes=args.apply,
            recolor=args.recolor,
            render_drafts=args.render_drafts,
            font_path=args.font,
            include_new_folder=args.include_new_folder,
            strict_palette=args.strict_palette,
        )
        counts = Counter(d.bucket for d in decisions)
        mode = "APPLY" if args.apply else "DRY-RUN"
        print(f"[name_localizer] Completed ({mode}) across {len(decisions)} JP textures:")
        for bucket in (
            BUCKET_EXISTING,
            BUCKET_EXACT_MATCH,
            BUCKET_NEEDS_RECOLOR,
            BUCKET_MISSING_MASTER,
            BUCKET_SPECIAL_STYLE,
        ):
            print(f"  - {bucket:22s}: {counts[bucket]}")
        print(f"  - Coverage report      : {reports['coverage_report']}")
        print(f"  - Visual gallery       : {reports['gallery']}")
        return 0

    if args.command == "promote":
        staging_dir = args.work_dir or (args.repo_root / "_work/name_localization")
        from_dirs = args.from_dir or [
            staging_dir / "Needs_Review_Recolored",
            staging_dir / "Draft_Rendered",
        ]
        result = promote_staged_assets(
            repo_root=args.repo_root,
            master_db=args.master_db,
            from_dirs=from_dirs,
            jp_dir=args.jp_dir,
            en_root=args.en_root,
            apply_changes=args.apply,
            fan_out=not args.no_fan_out,
            move_files=args.move,
        )
        mode = "APPLY" if args.apply else "DRY-RUN"
        print(f"[name_localizer] Promote ({mode}):")
        print(f"  - Promoted to Custom/  : {len(result['promoted'])}")
        print(f"  - Fanned out Generated : {len(result['fanned_out'])}")
        print(f"  - Skipped              : {len(result['skipped'])}")
        return 0

    if args.command == "organize-custom":
        moves = organize_custom_root(
            repo_root=args.repo_root,
            master_db=args.master_db,
            en_root=args.en_root,
            apply_changes=args.apply,
        )
        mode = "APPLY" if args.apply else "DRY-RUN"
        print(f"[name_localizer] Organize Custom ({mode}): {len(moves)} loose PNG(s)")
        for src, dst in moves:
            print(f"  {src.name} -> {dst}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
