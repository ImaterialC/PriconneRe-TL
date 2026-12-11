#!/usr/bin/env python3
"""Automated Name texture localization pipeline for PriconneRe-TL.

Implements Option 1 folder layout under src/BepInEx/Translation/en/Other/Alpha/Name:
  - Crunchyroll/<Character>/ : untouched official Global assets (read-only)
  - Generated/<Character>/   : auto-cloned / canvas-padded same-style matches
  - Custom/<Character>/      : user-created and promoted/approved custom assets

Unreviewed recolors, missing-master JP references, rendered drafts, and audit
reports are staged outside src/ under _work/name_localization/ so unfinished
files never leak into release archives or cause AlphaSwap.dll collisions.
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
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    PIL_AVAILABLE = True
except ImportError:
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFilter = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]
    PIL_AVAILABLE = False


CHARA_NAME_RE = re.compile(r"^chara_name_(\d+)\.png$", re.IGNORECASE)
PAREN_SUFFIX_RE = re.compile(r"\s*[\(\uFF08]([^\)\uFF09]+)[\)\uFF09]\s*$")
GARUPAN_TAG_RE = re.compile(
    r"\s*[\(\uFF08]\s*(?:garupan|gup|girls\s*(?:und|&)\s*panzer|ガルパン)\s*[\)\uFF09]\s*$",
    re.IGNORECASE,
)
INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*]+')
VA_SPLIT_RE = re.compile(r"\s*[・/／、,&＆]\s*")
VA_PREFIX_RE = re.compile(r"^(?:CV|VA)\s*[:：]\s*", re.IGNORECASE)
MAO_RE = re.compile(r"[MＭ]\s*[・･]\s*[AＡ]\s*[・･]\s*[OＯ]")
MAO_SENTINEL = "__PROTECTED_MAO_TOKEN__"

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
    "garupan",
    "gup",
    "girls und panzer",
    "girls & panzer",
    "ガルパン",
    "uma",
    "umamusume",
    "ウマ娘",
    "collab",
    "colab",
)

# Short ASCII markers that must match whole words to avoid false positives (e.g., "human").
WORD_BOUNDARY_COLLAB_MARKERS = frozenset({"gup", "uma"})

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

# Round 2 2D (V, S) LUT constants
LUT_V_BINS = 20
LUT_S_BINS = 16
ALIGN_MAX_SHIFT = 2
ALIGN_MIN_ALPHA_IOU = 0.80

# Round 2/3 draft rendering defaults
DEFAULT_EXCLUDED_DRAFT_IDS: frozenset[int] = frozenset({1185})
VA_LOCAL_REL_PATH = Path("src/BepInEx/Translation/en/Text/Character/2_Voice Actress.txt")
VA_REMOTE_HOST = "raw.githubusercontent.com"
VA_REMOTE_REPO = "ImaterialC/PriconneRe-TL"
VA_REMOTE_REF = "master"

# Fallback English romanizations for JP voice actresses not yet present in
# 2_Voice Actress.txt so Draft_Rendered/ contains zero untranslated kanji/kana.
FALLBACK_VA_MAP: dict[str, str] = {
    "河瀬茉希": "Maki Kawase",
    "花井美春": "Miharu Hanai",
    "富田美憂": "Miyu Tomita",
    "大久保瑠美": "Rumi Ōkubo",
    "長縄まりあ": "Maria Naganawa",
    "石見舞菜香": "Manaka Iwami",
    "関根明良": "Akira Sekine",
    "立花日菜": "Hina Tachibana",
    "坂本真綾": "Maaya Sakamoto",
    "桑島法子": "Hōko Kuwashima",
    "篠田みなみ": "Minami Shinoda",
    "豊田萌絵": "Moe Toyota",
    "若山詩音": "Shion Wakayama",
    "水橋かおり": "Kaori Mizuhashi",
    "皆川純子": "Junko Minagawa",
    "釘宮理恵": "Rie Kugimiya",
    "ファイルーズあい": "Fairouz Ai",
    "田中理恵": "Rie Tanaka",
}

# Canonical fan spellings keyed by normalized base character name so seasonal
# and future alt units inherit the same spelling without relying on texture IDs.
CHARACTER_NAME_OVERRIDES: dict[str, str] = {
    "rurui": "Lului",
    "ho-oh": "Ho-oh",
    "misogi & mimi & kyoka": "Misogi & Mimi & Kyouka",
    "qulia": "Quria",
    "louise-marie": "Louise Marie",
    "kyoka": "Kyouka",
}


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
    voice_jp: str = ""
    is_homonym: bool = False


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
    """Calibrated Pink <-> Golden HSV centers and directed 2D (V, S) LUTs."""

    pink_hue: float = 340.0
    pink_sat: float = 0.62
    pink_val: float = 0.92
    gold_hue: float = 42.0
    gold_sat: float = 0.72
    gold_val: float = 0.95
    pair_count: int = 0
    aligned_pair_count: int = 0
    v_bins: int = LUT_V_BINS
    s_bins: int = LUT_S_BINS
    populated_p2g_bins: int = 0
    populated_g2p_bins: int = 0
    # Flat (v_bins * s_bins) tables of (cos_h, sin_h, sat, val)
    pink_to_gold_lut: tuple[tuple[float, float, float, float], ...] = ()
    gold_to_pink_lut: tuple[tuple[float, float, float, float], ...] = ()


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
    source_en_voice_jp: str = ""
    output_path: Optional[Path] = None
    applied: bool = False
    recolored: bool = False
    draft_rendered: bool = False
    padded: bool = False
    padding_offset: str = ""
    voice_jp: str = ""
    voice_en: str = ""
    missing_master_path: Optional[Path] = None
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


def parse_id_list(values: Optional[Iterable[str]]) -> set[int]:
    """Parse comma- or whitespace-separated texture ID strings into a set of ints."""
    result: set[int] = set()
    if not values:
        return result
    for raw in values:
        for token in re.split(r"[\s,;]+", str(raw).strip()):
            if not token:
                continue
            result.add(int(token))
    return result


def normalize_voice_jp(voice: str) -> str:
    """Normalize Japanese VA string for deterministic parity comparisons."""
    cleaned = VA_PREFIX_RE.sub("", (voice or "").strip())
    return re.sub(r"[\s\u3000]+", "", cleaned).casefold()


def voices_conflict(voice_a: str, voice_b: str) -> bool:
    """Return True when two non-empty voice_jp strings disagree."""
    norm_a = normalize_voice_jp(voice_a)
    norm_b = normalize_voice_jp(voice_b)
    return bool(norm_a and norm_b and norm_a != norm_b)


def sanitize_folder_name(name: str) -> str:
    """Produce a safe, normalized cross-platform folder name."""
    cleaned = INVALID_FS_CHARS_RE.sub("_", name).strip().strip(".")
    if not cleaned:
        return "Unknown"
    if cleaned.islower() and cleaned.isalpha():
        return cleaned.capitalize()
    return cleaned


def _matches_collab_suffix(suffix_lower: str) -> bool:
    """Check whether a parenthetical suffix denotes a collaboration franchise."""
    if not suffix_lower:
        return False
    for marker in COLLAB_SUFFIX_MARKERS:
        if marker in WORD_BOUNDARY_COLLAB_MARKERS:
            if re.search(rf"(?<![a-z0-9]){re.escape(marker)}(?![a-z0-9])", suffix_lower):
                return True
        elif marker in suffix_lower:
            return True
    return False


def format_draft_display_name(record: UnitRecord) -> str:
    """Format Line 1 draft display text for collab and standard units.

    For Garupan collab units, preserves the normalized `(GuP)` suffix ONLY on
    homonym collisions (e.g. `1393 Maho (Garupan)` colliding with `1010 Maho` ->
    `Maho (GuP)`), and strips `(Garupan)` / `(GuP)` from non-colliding collab
    units (`1392 Miho (Garupan)` -> `Miho`, `1394 Erika (Garupan)` -> `Erika`).
    Non-Garupan collab tags (e.g. `Rin (IM@S CG)`) remain unchanged.
    """
    text = (record.base_character or record.unit_name).strip()
    if not text:
        return "Unknown"
    if record.is_collab and GARUPAN_TAG_RE.search(text):
        if record.is_homonym:
            return GARUPAN_TAG_RE.sub(" (GuP)", text).strip()
        return GARUPAN_TAG_RE.sub("", text).strip()
    return text


def resolve_character_identity(
    unit_name: str,
    texture_id: int,
    known_collab_names: set[str],
    preferred_folder_map: dict[str, str],
    force_collab_homonym: bool = False,
    unit_name_jp: str = "",
) -> tuple[str, str, str, bool, bool]:
    """Return (base_character, character_key, folder_name, is_collab, is_duo).

    Strips seasonal/costume parentheticals while protecting collab characters
    (for example Rin vs. Rin (IM@S CG), Maho vs. Maho (Garupan)), voice-split
    homonyms, and multi-character duo units identified by name delimiters.
    """
    raw = canonicalize_character_name(unit_name.strip())
    if not raw:
        return "", f"unknown::{texture_id}", "Unknown", False, False

    is_duo = has_duo_marker(raw) or has_duo_marker(unit_name_jp)
    if is_duo:
        norm = raw.casefold()
        return raw, f"duo::{norm}", "[Duo]", False, True

    match = PAREN_SUFFIX_RE.search(raw)
    suffix = match.group(1).strip() if match else ""
    suffix_lower = suffix.casefold()

    if force_collab_homonym or _matches_collab_suffix(suffix_lower):
        base = raw
        return base, f"collab::{base.casefold()}", "[Colab]", True, False

    base = PAREN_SUFFIX_RE.sub("", raw).strip() if match else raw
    base_lower = base.casefold()

    if base_lower in known_collab_names or raw.casefold() in known_collab_names:
        return base, f"collab::{base_lower}", "[Colab]", True, False

    folder = preferred_folder_map.get(base_lower, sanitize_folder_name(base))
    return base, f"chara::{base_lower}", folder, False, False


def has_duo_marker(name: str) -> bool:
    """Return whether a unit name explicitly joins multiple characters."""
    return "&" in name or "\uFF06" in name


def canonicalize_character_name(name: str) -> str:
    """Apply locked fan spellings to a character base while retaining alt tags."""
    text = name.strip()
    if not text:
        return text
    # Master databases can join ambiguous values with this delimiter.
    if " | " in text:
        return " | ".join(canonicalize_character_name(part) for part in text.split(" | "))
    match = PAREN_SUFFIX_RE.search(text)
    base = text[: match.start()].strip() if match else text
    canonical = CHARACTER_NAME_OVERRIDES.get(base.casefold())
    if canonical is None:
        return text
    return f"{canonical} {match.group(0)}" if match else canonical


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
    """Load and validate unit_data and unit_profile metadata (including voice) from master.db.

    Performs automatic voice-driven homonym isolation: if a parenthetical unit
    shares its stripped base name with another unit carrying a different non-empty
    voice_jp (e.g., 1393 Maho (Garupan) vs. 1010 Maho), it is classified as a
    distinct [Colab] character preserving its parenthetical tag in base_character.
    """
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
                prof_voice = "voice" if "voice" in prof_cols else "'' AS voice"
                for prow in conn.execute(
                    f"SELECT unit_id, unit_name, {prof_jp}, {prof_voice} FROM unit_profile"
                ).fetchall():
                    profile_by_unit[int(prow["unit_id"])] = prow
    finally:
        conn.close()

    by_texture: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for row in unit_rows:
        uid = int(row["unit_id"])
        by_texture[uid // 100].append(row)

    prelim: list[dict[str, Any]] = []
    all_profile_mismatches: list[dict[str, Any]] = []
    base_voices_by_stripped: dict[str, set[str]] = defaultdict(set)
    all_voices_by_stripped: dict[str, set[str]] = defaultdict(set)

    for texture_id, candidates in sorted(by_texture.items()):
        unit_ids = tuple(sorted({int(r["unit_id"]) for r in candidates}))
        orig_ids = tuple(
            sorted({int(r["original_unit_id"]) for r in candidates if r["original_unit_id"]})
        )
        names = sorted(
            {
                canonicalize_character_name(str(r["unit_name"] or "").strip())
                for r in candidates
                if r["unit_name"]
            }
        )
        jp_names = sorted(
            {str(r["unit_name_jp"] or "").strip() for r in candidates if r["unit_name_jp"]}
        )
        rarities = sorted({int(r["rarity"]) for r in candidates if r["rarity"] is not None})

        mismatches_for_tex: list[str] = []
        matched_profiles = 0
        voices: list[str] = []
        for row in candidates:
            uid = int(row["unit_id"])
            prof = profile_by_unit.get(uid)
            if prof is not None:
                matched_profiles += 1
                voice_val = str(prof["voice"] or "").strip()
                if voice_val and voice_val not in voices:
                    voices.append(voice_val)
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

        voice_jp = voices[0] if voices else ""
        norm_voice = normalize_voice_jp(voice_jp)
        is_duo = has_duo_marker(unit_name) or any(has_duo_marker(name) for name in jp_names)
        has_paren = bool(PAREN_SUFFIX_RE.search(unit_name))
        stripped_key = PAREN_SUFFIX_RE.sub("", unit_name).strip().casefold()

        if not is_duo and stripped_key and norm_voice:
            all_voices_by_stripped[stripped_key].add(norm_voice)
            if not has_paren:
                base_voices_by_stripped[stripped_key].add(norm_voice)

        prelim.append(
            {
                "texture_id": texture_id,
                "unit_ids": unit_ids,
                "orig_ids": orig_ids,
                "unit_name": unit_name,
                "unit_name_jp": unit_name_jp,
                "rarity": rarity,
                "target_style": target_style,
                "mapping_status": mapping_status,
                "profile_status": profile_status,
                "profile_mismatches": tuple(mismatches_for_tex),
                "voice_jp": voice_jp,
                "norm_voice": norm_voice,
                "is_duo": is_duo,
                "has_paren": has_paren,
                "stripped_key": stripped_key,
            }
        )

    records: dict[int, UnitRecord] = {}
    for item in prelim:
        texture_id = item["texture_id"]
        stripped_key = item["stripped_key"]
        norm_voice = item["norm_voice"]
        force_homonym = False

        if item["has_paren"] and not item["is_duo"] and stripped_key and norm_voice:
            base_voices = base_voices_by_stripped.get(stripped_key, set())
            all_voices = all_voices_by_stripped.get(stripped_key, set())
            if base_voices:
                # Split parenthetical units whose VA disagrees with the un-parenthesized base character.
                if norm_voice not in base_voices:
                    force_homonym = True
            elif len(all_voices) > 1:
                # No un-parenthesized base unit exists, but multiple parenthetical units disagree on VA.
                force_homonym = True

        base_char, char_key, folder_name, is_collab, is_duo = resolve_character_identity(
            unit_name=item["unit_name"],
            texture_id=texture_id,
            known_collab_names=known_collab_names,
            preferred_folder_map=preferred_folder_map,
            force_collab_homonym=force_homonym,
            unit_name_jp=item["unit_name_jp"],
        )

        records[texture_id] = UnitRecord(
            texture_id=texture_id,
            unit_ids=item["unit_ids"],
            original_unit_ids=item["orig_ids"],
            unit_name=item["unit_name"],
            unit_name_jp=item["unit_name_jp"],
            rarity=item["rarity"],
            target_style=item["target_style"],
            base_character=base_char,
            character_key=char_key,
            folder_name=folder_name,
            is_collab=is_collab,
            is_duo=is_duo,
            mapping_status=item["mapping_status"],
            profile_status=item["profile_status"],
            profile_mismatches=item["profile_mismatches"],
            voice_jp=item["voice_jp"],
            is_homonym=force_homonym,
        )

    return records, all_profile_mismatches


def scan_en_name_tree(
    en_root: Path,
    include_new_folder: bool = False,
    ignore_generated: bool = False,
) -> tuple[dict[int, list[AssetInfo]], set[int], dict[str, str], set[int]]:
    """Index existing EN Name assets under src/.../Other/Alpha/Name.

    When ignore_generated=True, files inside Generated/ are skipped so repeated
    pipeline runs remain idempotent and never reclassify Generated/ as EXISTING.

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

        if ignore_generated and parts_lower and parts_lower[0] == "generated":
            continue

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


def _parse_va_translation_text(text: str) -> dict[str, str]:
    """Parse JP=EN voice actress mappings from 2_Voice Actress.txt content."""
    mapping: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("//") or line.startswith("#"):
            continue
        if line.startswith("r:") or line.startswith("sr:"):
            continue
        if "=" not in line:
            continue
        jp_part, en_part = line.split("=", 1)
        jp_clean = jp_part.strip()
        en_clean = en_part.strip()
        if not jp_clean or not en_clean:
            continue
        mapping[jp_clean] = en_clean
        compact = re.sub(r"[\s\u3000]+", "", jp_clean)
        if compact and compact not in mapping:
            mapping[compact] = en_clean
    return mapping


def _build_remote_va_url() -> str:
    encoded_rel = urllib.parse.quote(VA_LOCAL_REL_PATH.as_posix(), safe="/")
    return f"https://{VA_REMOTE_HOST}/{VA_REMOTE_REPO}/{VA_REMOTE_REF}/{encoded_rel}"


def load_va_translation_map(
    repo_root: Path,
    va_map_path: Optional[Path] = None,
    allow_remote_fetch: bool = True,
) -> dict[str, str]:
    """Load JP -> EN voice actress table (FALLBACK_VA_MAP overlaid by 2_Voice Actress.txt)."""
    merged: dict[str, str] = {}
    for jp_name, en_name in FALLBACK_VA_MAP.items():
        merged[jp_name] = en_name
        compact = re.sub(r"[\s\u3000]+", "", jp_name)
        if compact:
            merged[compact] = en_name

    local_path = va_map_path or (repo_root / VA_LOCAL_REL_PATH)
    if local_path.is_file():
        merged.update(_parse_va_translation_text(local_path.read_text(encoding="utf-8-sig")))
        return merged

    if not allow_remote_fetch:
        return merged

    try:
        req = urllib.request.Request(
            _build_remote_va_url(),
            headers={"User-Agent": "PriconneRe-TL-name-localizer/3.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            payload = response.read().decode("utf-8-sig", errors="replace")
        merged.update(_parse_va_translation_text(payload))
    except Exception:
        pass
    return merged


def translate_va_name(voice_jp: str, va_map: dict[str, str]) -> str:
    """Translate single or multi-VA Japanese voice credits while protecting M・A・O."""
    raw = VA_PREFIX_RE.sub("", (voice_jp or "").strip()).strip()
    if not raw or raw in {"-", "—", "―", "?", "???", "？？？", "なし", "不明"}:
        return ""

    # Protect M・A・O / Ｍ・Ａ・Ｏ before checking maps or splitting on '・'.
    protected = MAO_RE.sub(MAO_SENTINEL, raw)
    if protected == MAO_SENTINEL:
        return "M・A・O"

    if raw in va_map:
        return normalize_va_delimiters(va_map[raw])
    compact_full = re.sub(r"[\s\u3000]+", "", raw)
    if compact_full in va_map:
        return normalize_va_delimiters(va_map[compact_full])

    parts = [p.strip() for p in VA_SPLIT_RE.split(protected) if p.strip()]
    if not parts:
        return ""

    translated: list[str] = []
    for part in parts:
        if part == MAO_SENTINEL:
            translated.append("M・A・O")
            continue
        restored = part.replace(MAO_SENTINEL, "M・A・O")
        if restored in va_map:
            translated.append(va_map[restored])
            continue
        compact = re.sub(r"[\s\u3000]+", "", restored)
        if compact in va_map:
            translated.append(va_map[compact])
            continue
        translated.append(restored)

    if len(translated) == 1:
        return translated[0]
    if len(translated) == 2:
        return f"{translated[0]} & {translated[1]}"
    return ", ".join(translated[:-1]) + f" & {translated[-1]}"


def normalize_va_delimiters(voice_en: str) -> str:
    """Format a translated multi-VA list consistently as A & B / A, B & C."""
    protected = MAO_RE.sub(MAO_SENTINEL, (voice_en or "").strip())
    parts = [part.strip() for part in re.split(r"\s*(?:,|&)\s*", protected) if part.strip()]
    parts = [part.replace(MAO_SENTINEL, "M・A・O") for part in parts]
    if len(parts) < 2:
        return parts[0] if parts else ""
    if len(parts) == 2:
        return f"{parts[0]} & {parts[1]}"
    return ", ".join(parts[:-1]) + f" & {parts[-1]}"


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


def _is_neutral_shadow(sat: float, val: float) -> bool:
    """True for neutral gray drop-shadow pixels that must never be tinted."""
    return sat < 0.08 and val < 0.72


def _in_style_hue_band(deg: float, style: str, sat: float, val: float) -> bool:
    """Broad hue membership test supporting both saturated strokes and pale highlights."""
    if sat < 0.12 and val >= 0.72:
        if style == STYLE_PINK:
            return deg >= 255.0 or deg <= 55.0
        return 0.0 <= deg <= 115.0 or deg >= 340.0
    if style == STYLE_PINK:
        return deg >= 280.0 or deg <= 30.0
    return 8.0 <= deg <= 88.0


def _alpha_iou_for_shift(
    pa: bytes,
    ga: bytes,
    width: int,
    height: int,
    dx: int,
    dy: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    step: int = 1,
) -> float:
    """Compute IoU of opaque (alpha >= 128) pixels when gold is shifted by (dx, dy)."""
    inter = 0
    union = 0
    for y in range(y0, y1, step):
        gy = y + dy
        row_p = y * width
        valid_gy = 0 <= gy < height
        row_g = gy * width if valid_gy else 0
        for x in range(x0, x1, step):
            p_on = pa[row_p + x] >= 128
            gx = x + dx
            g_on = valid_gy and (0 <= gx < width) and (ga[row_g + gx] >= 128)
            if p_on or g_on:
                union += 1
                if p_on and g_on:
                    inter += 1
    return (inter / union) if union > 0 else 0.0


def _find_best_alpha_alignment(
    pink_rgba: Any,
    gold_rgba: Any,
    max_shift: int = ALIGN_MAX_SHIFT,
) -> tuple[float, int, int]:
    """Find small integer offset (dx, dy) in [-max_shift..max_shift] maximizing alpha IoU."""
    width, height = pink_rgba.size
    if gold_rgba.size != (width, height):
        return 0.0, 0, 0

    pa_img = pink_rgba.getchannel("A")
    ga_img = gold_rgba.getchannel("A")
    p_box = pa_img.point(lambda a: 255 if a >= 128 else 0).getbbox()
    g_box = ga_img.point(lambda a: 255 if a >= 128 else 0).getbbox()
    if p_box is None or g_box is None:
        return 0.0, 0, 0

    x0 = max(0, min(p_box[0], g_box[0]) - max_shift)
    y0 = max(0, min(p_box[1], g_box[1]) - max_shift)
    x1 = min(width, max(p_box[2], g_box[2]) + max_shift)
    y1 = min(height, max(p_box[3], g_box[3]) + max_shift)

    pa = pa_img.tobytes()
    ga = ga_img.tobytes()

    coarse_scores: list[tuple[float, int, int]] = []
    for dy in range(-max_shift, max_shift + 1):
        for dx in range(-max_shift, max_shift + 1):
            score = _alpha_iou_for_shift(pa, ga, width, height, dx, dy, x0, y0, x1, y1, step=2)
            coarse_scores.append((score, dx, dy))

    coarse_scores.sort(key=lambda item: item[0], reverse=True)
    best_iou = 0.0
    best_dx = 0
    best_dy = 0
    for _, dx, dy in coarse_scores[:4]:
        exact_iou = _alpha_iou_for_shift(pa, ga, width, height, dx, dy, x0, y0, x1, y1, step=1)
        if exact_iou > best_iou:
            best_iou = exact_iou
            best_dx = dx
            best_dy = dy

    return best_iou, best_dx, best_dy


def _finalize_2d_lut(
    accum: list[list[float]],
    v_bins: int,
    s_bins: int,
    fallback_hue: float,
    fallback_sat_ratio: float,
    fallback_val_ratio: float,
) -> tuple[tuple[tuple[float, float, float, float], ...], int]:
    """Finalize a (v_bins x s_bins) LUT and inverse-distance fill empty cells.

    Each accumulator entry is [sum_cos, sum_sin, sum_s, sum_v, count].
    Returns (flat_lut_of_(cos_h, sin_h, s, v), populated_bin_count).
    """
    total = v_bins * s_bins
    populated: list[tuple[int, int, float, float, float, float]] = []
    grid: list[Optional[tuple[float, float, float, float]]] = [None] * total

    for idx in range(total):
        sum_cos, sum_sin, sum_s, sum_v, count = accum[idx]
        if count > 0.0:
            mag = math.hypot(sum_cos, sum_sin)
            if mag > 1e-9:
                cos_h = sum_cos / mag
                sin_h = sum_sin / mag
            else:
                rad = math.radians(fallback_hue)
                cos_h = math.cos(rad)
                sin_h = math.sin(rad)
            mean_s = max(0.0, min(1.0, sum_s / count))
            mean_v = max(0.0, min(1.0, sum_v / count))
            grid[idx] = (cos_h, sin_h, mean_s, mean_v)
            iv = idx // s_bins
            is_ = idx % s_bins
            populated.append((iv, is_, cos_h, sin_h, mean_s, mean_v))

    if not populated:
        rad = math.radians(fallback_hue)
        cos_f = math.cos(rad)
        sin_f = math.sin(rad)
        fallback_grid: list[tuple[float, float, float, float]] = []
        for iv in range(v_bins):
            vc = (iv + 0.5) / v_bins
            tv = max(0.0, min(1.0, vc * fallback_val_ratio))
            for is_ in range(s_bins):
                sc = (is_ + 0.5) / s_bins
                ts = max(0.0, min(1.0, sc * fallback_sat_ratio))
                fallback_grid.append((cos_f, sin_f, ts, tv))
        return tuple(fallback_grid), 0

    filled: list[tuple[float, float, float, float]] = []
    for iv in range(v_bins):
        for is_ in range(s_bins):
            idx = iv * s_bins + is_
            existing = grid[idx]
            if existing is not None:
                filled.append(existing)
                continue
            w_sum = 0.0
            c_sum = 0.0
            sn_sum = 0.0
            s_sum = 0.0
            v_sum = 0.0
            for pv, ps, pc, psn, p_sat, p_val in populated:
                dv = (iv - pv) / v_bins
                ds = (is_ - ps) / s_bins
                d2 = dv * dv + ds * ds + 1e-6
                w = 1.0 / (d2 * math.sqrt(d2))
                w_sum += w
                c_sum += w * pc
                sn_sum += w * psn
                s_sum += w * p_sat
                v_sum += w * p_val
            mag = math.hypot(c_sum, sn_sum)
            if mag > 1e-9:
                cos_h = c_sum / mag
                sin_h = sn_sum / mag
            else:
                rad = math.radians(fallback_hue)
                cos_h = math.cos(rad)
                sin_h = math.sin(rad)
            filled.append(
                (
                    cos_h,
                    sin_h,
                    max(0.0, min(1.0, s_sum / w_sum)),
                    max(0.0, min(1.0, v_sum / w_sum)),
                )
            )

    return tuple(filled), len(populated)


def _lookup_2d_lut(
    lut: tuple[tuple[float, float, float, float], ...],
    v_bins: int,
    s_bins: int,
    val: float,
    sat: float,
) -> tuple[float, float, float]:
    """Bilinearly sample (hue_deg, sat, val) from a 2D (V, S) LUT."""
    fv = max(0.0, min(v_bins - 1.0, val * v_bins - 0.5))
    fs = max(0.0, min(s_bins - 1.0, sat * s_bins - 0.5))
    v0 = int(math.floor(fv))
    s0 = int(math.floor(fs))
    v1 = min(v_bins - 1, v0 + 1)
    s1 = min(s_bins - 1, s0 + 1)
    tv = fv - v0
    ts = fs - s0

    w00 = (1.0 - tv) * (1.0 - ts)
    w01 = (1.0 - tv) * ts
    w10 = tv * (1.0 - ts)
    w11 = tv * ts

    c00, sn00, s00, v00 = lut[v0 * s_bins + s0]
    c01, sn01, s01, v01 = lut[v0 * s_bins + s1]
    c10, sn10, s10, v10 = lut[v1 * s_bins + s0]
    c11, sn11, s11, v11 = lut[v1 * s_bins + s1]

    cos_h = w00 * c00 + w01 * c01 + w10 * c10 + w11 * c11
    sin_h = w00 * sn00 + w01 * sn01 + w10 * sn10 + w11 * sn11
    out_h = math.degrees(math.atan2(sin_h, cos_h)) % 360.0
    out_s = max(0.0, min(1.0, w00 * s00 + w01 * s01 + w10 * s10 + w11 * s11))
    out_v = max(0.0, min(1.0, w00 * v00 + w01 * v01 + w10 * v10 + w11 * v11))
    return out_h, out_s, out_v


def calibrate_recolor_profile(
    templates_by_char: dict[str, dict[str, list[AssetInfo]]],
) -> PaletteCalibration:
    """Train directed 2D (V, S) Pink <-> Golden LUTs from pixel-aligned Crunchyroll pairs."""
    v_bins = LUT_V_BINS
    s_bins = LUT_S_BINS

    if not PIL_AVAILABLE:
        p2g, _ = _finalize_2d_lut([[0.0] * 5 for _ in range(v_bins * s_bins)], v_bins, s_bins, 42.0, 1.10, 1.03)
        g2p, _ = _finalize_2d_lut([[0.0] * 5 for _ in range(v_bins * s_bins)], v_bins, s_bins, 340.0, 0.90, 0.97)
        return PaletteCalibration(pink_to_gold_lut=p2g, gold_to_pink_lut=g2p)

    p2g_accum: list[list[float]] = [[0.0, 0.0, 0.0, 0.0, 0.0] for _ in range(v_bins * s_bins)]
    g2p_accum: list[list[float]] = [[0.0, 0.0, 0.0, 0.0, 0.0] for _ in range(v_bins * s_bins)]

    pink_hues: list[float] = []
    pink_sats: list[float] = []
    pink_vals: list[float] = []
    gold_hues: list[float] = []
    gold_sats: list[float] = []
    gold_vals: list[float] = []
    pair_count = 0
    aligned_pair_count = 0

    for style_map in templates_by_char.values():
        pink_assets = [a for a in style_map.get(STYLE_PINK, []) if a.provenance == "Crunchyroll"]
        gold_assets = [a for a in style_map.get(STYLE_GOLDEN, []) if a.provenance == "Crunchyroll"]
        if not pink_assets or not gold_assets:
            continue

        same_dim_pairs = [
            (p_asset, g_asset)
            for p_asset in pink_assets
            for g_asset in gold_assets
            if (p_asset.width, p_asset.height) == (g_asset.width, g_asset.height)
        ]
        if not same_dim_pairs:
            continue
        pair_count += 1

        best_candidate: Optional[tuple[float, int, int, AssetInfo, AssetInfo]] = None
        for p_asset, g_asset in same_dim_pairs:
            with Image.open(p_asset.path) as pi, Image.open(g_asset.path) as gi:
                p_rgba = pi.convert("RGBA")
                g_rgba = gi.convert("RGBA")
                iou, dx, dy = _find_best_alpha_alignment(p_rgba, g_rgba, max_shift=ALIGN_MAX_SHIFT)
            if best_candidate is None or iou > best_candidate[0]:
                best_candidate = (iou, dx, dy, p_asset, g_asset)

        if best_candidate is None or best_candidate[0] < ALIGN_MIN_ALPHA_IOU:
            continue

        _, best_dx, best_dy, best_p, best_g = best_candidate
        aligned_pair_count += 1

        with Image.open(best_p.path) as pi, Image.open(best_g.path) as gi:
            p_rgba = pi.convert("RGBA")
            g_rgba = gi.convert("RGBA")
            width, height = p_rgba.size
            p_bytes = p_rgba.tobytes()
            g_bytes = g_rgba.tobytes()

        for y in range(height):
            gy = y + best_dy
            if gy < 0 or gy >= height:
                continue
            p_row = y * width * 4
            g_row = gy * width * 4
            for x in range(width):
                gx = x + best_dx
                if gx < 0 or gx >= width:
                    continue
                po = p_row + x * 4
                pa = p_bytes[po + 3]
                if pa < 180:
                    continue
                go = g_row + gx * 4
                ga = g_bytes[go + 3]
                if ga < 180:
                    continue

                pr, pg, pb = p_bytes[po], p_bytes[po + 1], p_bytes[po + 2]
                gr, gg, gb = g_bytes[go], g_bytes[go + 1], g_bytes[go + 2]

                ph, ps, pv = colorsys.rgb_to_hsv(pr / 255.0, pg / 255.0, pb / 255.0)
                gh, gs, gv = colorsys.rgb_to_hsv(gr / 255.0, gg / 255.0, gb / 255.0)
                p_deg = ph * 360.0
                g_deg = gh * 360.0

                if ps >= 0.012 and not _is_neutral_shadow(ps, pv):
                    if _in_style_hue_band(p_deg, STYLE_PINK, ps, pv) and (
                        gs < 0.05 or _in_style_hue_band(g_deg, STYLE_GOLDEN, gs, gv)
                    ):
                        iv = min(v_bins - 1, max(0, int(pv * v_bins)))
                        is_ = min(s_bins - 1, max(0, int(ps * s_bins)))
                        cell = p2g_accum[iv * s_bins + is_]
                        g_rad = math.radians(g_deg)
                        cell[0] += math.cos(g_rad)
                        cell[1] += math.sin(g_rad)
                        cell[2] += gs
                        cell[3] += gv
                        cell[4] += 1.0
                        if ps >= 0.22 and pv >= 0.20:
                            pink_hues.append(p_deg)
                            pink_sats.append(ps)
                            pink_vals.append(pv)

                if gs >= 0.012 and not _is_neutral_shadow(gs, gv):
                    if _in_style_hue_band(g_deg, STYLE_GOLDEN, gs, gv) and (
                        ps < 0.05 or _in_style_hue_band(p_deg, STYLE_PINK, ps, pv)
                    ):
                        iv = min(v_bins - 1, max(0, int(gv * v_bins)))
                        is_ = min(s_bins - 1, max(0, int(gs * s_bins)))
                        cell = g2p_accum[iv * s_bins + is_]
                        p_rad = math.radians(p_deg)
                        cell[0] += math.cos(p_rad)
                        cell[1] += math.sin(p_rad)
                        cell[2] += ps
                        cell[3] += pv
                        cell[4] += 1.0
                        if gs >= 0.22 and gv >= 0.20:
                            gold_hues.append(g_deg)
                            gold_sats.append(gs)
                            gold_vals.append(gv)

    pink_hue = _circular_mean_deg(pink_hues) if pink_hues else 340.0
    pink_sat = (sum(pink_sats) / len(pink_sats)) if pink_sats else 0.62
    pink_val = (sum(pink_vals) / len(pink_vals)) if pink_vals else 0.92
    gold_hue = _circular_mean_deg(gold_hues) if gold_hues else 42.0
    gold_sat = (sum(gold_sats) / len(gold_sats)) if gold_sats else 0.72
    gold_val = (sum(gold_vals) / len(gold_vals)) if gold_vals else 0.95

    p2g_sat_ratio = max(0.75, min(1.35, gold_sat / max(pink_sat, 0.05)))
    p2g_val_ratio = max(0.85, min(1.15, gold_val / max(pink_val, 0.05)))
    g2p_sat_ratio = max(0.75, min(1.35, pink_sat / max(gold_sat, 0.05)))
    g2p_val_ratio = max(0.85, min(1.15, pink_val / max(gold_val, 0.05)))

    p2g_lut, p2g_pop = _finalize_2d_lut(
        p2g_accum, v_bins, s_bins, gold_hue, p2g_sat_ratio, p2g_val_ratio
    )
    g2p_lut, g2p_pop = _finalize_2d_lut(
        g2p_accum, v_bins, s_bins, pink_hue, g2p_sat_ratio, g2p_val_ratio
    )

    return PaletteCalibration(
        pink_hue=pink_hue,
        pink_sat=pink_sat,
        pink_val=pink_val,
        gold_hue=gold_hue,
        gold_sat=gold_sat,
        gold_val=gold_val,
        pair_count=pair_count,
        aligned_pair_count=aligned_pair_count,
        v_bins=v_bins,
        s_bins=s_bins,
        populated_p2g_bins=p2g_pop,
        populated_g2p_bins=g2p_pop,
        pink_to_gold_lut=p2g_lut,
        gold_to_pink_lut=g2p_lut,
    )


def can_pad_canvas(
    src_size: tuple[int, int],
    dst_size: tuple[int, int],
) -> Optional[tuple[int, int]]:
    """Return centering offset (dx, dy) if src_size can be padded cleanly to dst_size.

    Specifically resolves 256x128 EN -> 512x128 JP at offset (128, 0) with zero resizing.
    """
    src_w, src_h = src_size
    dst_w, dst_h = dst_size
    if src_w < dst_w and src_h == dst_h and (dst_w - src_w) % 2 == 0:
        return ((dst_w - src_w) // 2, 0)
    return None


def pad_rgba_image(
    rgba_img: Any,
    target_size: tuple[int, int],
    offset: tuple[int, int],
) -> Any:
    """Place an RGBA image onto a larger transparent RGBA canvas with zero resampling."""
    canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
    canvas.paste(rgba_img, offset)
    return canvas


def pad_png_canvas(
    src_path: Path,
    dst_path: Path,
    target_size: tuple[int, int],
    offset: tuple[int, int],
) -> None:
    """Center an untouched EN PNG onto a larger transparent RGBA canvas."""
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is required for canvas padding. Install with: pip install Pillow")
    with Image.open(src_path) as img:
        rgba = img.convert("RGBA")
        padded = pad_rgba_image(rgba, target_size, offset)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        padded.save(dst_path, format="PNG")


def recolor_png(
    src_path: Path,
    dst_path: Path,
    src_style: str,
    dst_style: str,
    calibration: PaletteCalibration,
    pad_target_size: Optional[tuple[int, int]] = None,
    pad_offset: Optional[tuple[int, int]] = None,
) -> None:
    """Recolor a Pink <-> Golden nameplate using the directed 2D (V, S) LUT.

    Preserves exact alpha and neutral gray drop shadow (sat < 0.08 and val < 0.72),
    feathers smoothly over sat 0.012..0.05 so pale highlights remap cleanly without
    color banding, and optionally pads onto a larger transparent canvas after recoloring.
    """
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is required for --recolor. Install with: pip install Pillow")
    if {src_style, dst_style} != {STYLE_PINK, STYLE_GOLDEN}:
        raise ValueError(f"Unsupported recolor transition: {src_style} -> {dst_style}")

    v_bins = calibration.v_bins or LUT_V_BINS
    s_bins = calibration.s_bins or LUT_S_BINS

    if src_style == STYLE_PINK:
        src_h = calibration.pink_hue
        lut = calibration.pink_to_gold_lut
        if not lut:
            lut, _ = _finalize_2d_lut(
                [[0.0] * 5 for _ in range(v_bins * s_bins)],
                v_bins,
                s_bins,
                calibration.gold_hue,
                max(0.75, min(1.35, calibration.gold_sat / max(calibration.pink_sat, 0.05))),
                max(0.85, min(1.15, calibration.gold_val / max(calibration.pink_val, 0.05))),
            )
    else:
        src_h = calibration.gold_hue
        lut = calibration.gold_to_pink_lut
        if not lut:
            lut, _ = _finalize_2d_lut(
                [[0.0] * 5 for _ in range(v_bins * s_bins)],
                v_bins,
                s_bins,
                calibration.pink_hue,
                max(0.75, min(1.35, calibration.pink_sat / max(calibration.gold_sat, 0.05))),
                max(0.85, min(1.15, calibration.pink_val / max(calibration.gold_val, 0.05))),
            )

    with Image.open(src_path) as img:
        rgba = img.convert("RGBA")
        pixels = list(rgba.getdata())
        recolored: list[tuple[int, int, int, int]] = []

        for red, green, blue, alpha in pixels:
            if alpha == 0:
                recolored.append((red, green, blue, alpha))
                continue

            hue, sat, val = colorsys.rgb_to_hsv(red / 255.0, green / 255.0, blue / 255.0)
            if sat < 0.012 or _is_neutral_shadow(sat, val):
                recolored.append((red, green, blue, alpha))
                continue

            if sat < 0.05:
                sat_weight = (sat - 0.012) / (0.05 - 0.012)
            else:
                sat_weight = 1.0

            deg = hue * 360.0
            abs_delta = abs(_hue_diff_deg(deg, src_h))

            if sat < 0.12 and val >= 0.72:
                # Wider angular gate for pale pastel top highlights where 8-bit RGB quantizes hue.
                if abs_delta <= 68.0:
                    hue_weight = 1.0
                elif abs_delta < 98.0:
                    hue_weight = (98.0 - abs_delta) / 30.0
                else:
                    recolored.append((red, green, blue, alpha))
                    continue
            else:
                if abs_delta <= 48.0:
                    hue_weight = 1.0
                elif abs_delta < 72.0:
                    hue_weight = (72.0 - abs_delta) / 24.0
                else:
                    recolored.append((red, green, blue, alpha))
                    continue

            weight = sat_weight * hue_weight
            if weight <= 0.0:
                recolored.append((red, green, blue, alpha))
                continue

            lut_h, lut_s, lut_v = _lookup_2d_lut(lut, v_bins, s_bins, val, sat)
            nr_f, ng_f, nb_f = colorsys.hsv_to_rgb(lut_h / 360.0, lut_s, lut_v)
            tr, tg, tb = nr_f * 255.0, ng_f * 255.0, nb_f * 255.0

            if weight >= 0.999:
                out_r = int(round(tr))
                out_g = int(round(tg))
                out_b = int(round(tb))
            else:
                out_r = int(round(red + (tr - red) * weight))
                out_g = int(round(green + (tg - green) * weight))
                out_b = int(round(blue + (tb - blue) * weight))

            recolored.append(
                (
                    max(0, min(255, out_r)),
                    max(0, min(255, out_g)),
                    max(0, min(255, out_b)),
                    alpha,
                )
            )

        out = Image.new("RGBA", rgba.size)
        out.putdata(recolored)
        if pad_target_size is not None and pad_offset is not None:
            out = pad_rgba_image(out, pad_target_size, pad_offset)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        out.save(dst_path, format="PNG")


def resolve_draft_font(font_path: Optional[Path] = None) -> Optional[Path]:
    """Resolve a non-condensed Bold sans-serif font (DejaVuSans-Bold on Linux CI, Arial Bold on Windows/macOS)."""
    if font_path is not None:
        if font_path.is_file():
            return font_path
        raise FileNotFoundError(f"Font file not found: {font_path}")

    candidates = [
        # Ubuntu / Linux (non-condensed Bold matching Official Crunchyroll glyph width & macron coverage)
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
        # Windows (Arial Bold / Arial Rounded MT Bold)
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/ARIALBD.TTF"),
        Path("C:/Windows/Fonts/ARLRDBD.TTF"),
        # macOS (Arial Bold)
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/Library/Fonts/Arial Bold.ttf"),
        # Condensed/Narrow fallbacks only if no standard Bold font is installed
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"),
        Path("C:/Windows/Fonts/ARIALNB.TTF"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    linux_fonts = Path("/usr/share/fonts")
    if linux_fonts.is_dir():
        preferred_names = (
            "DejaVuSans-Bold.ttf",
            "LiberationSans-Bold.ttf",
            "DejaVuSansCondensed-Bold.ttf",
            "LiberationSansNarrow-Bold.ttf",
        )
        for name in preferred_names:
            for found in linux_fonts.rglob(name):
                if found.is_file():
                    return found

    return None


def _is_narrow_font(font_path: Path) -> bool:
    """True when font_path is already a Narrow or Condensed typeface."""
    name = font_path.name.casefold()
    return ("narrow" in name) or ("condensed" in name) or (name in {"arialnb.ttf", "arialnbi.ttf"})


def _apply_edge_feather(alpha_img: Any, margin_px: int = 4, ramp_px: int = 10) -> Any:
    """Smoothly taper glow alpha to 0 near canvas edges so wide cloud halos never clip hard."""
    width, height = alpha_img.size

    def _ramp(idx: int, limit: int) -> float:
        dist = min(idx, limit - 1 - idx)
        if dist < margin_px:
            return 0.0
        if dist < margin_px + ramp_px:
            return (dist - margin_px) / float(ramp_px)
        return 1.0

    rx = [_ramp(x, width) for x in range(width)]
    ry = [_ramp(y, height) for y in range(height)]
    src = alpha_img.tobytes()
    out = bytearray(len(src))
    for y in range(height):
        wy = ry[y]
        if wy <= 0.0:
            continue
        row_off = y * width
        if wy >= 0.999:
            for x in range(width):
                wx = rx[x]
                if wx >= 0.999:
                    out[row_off + x] = src[row_off + x]
                elif wx > 0.0:
                    out[row_off + x] = int(src[row_off + x] * wx)
        else:
            for x in range(width):
                wx = rx[x]
                if wx > 0.0:
                    out[row_off + x] = int(src[row_off + x] * wy * wx)
    return Image.frombytes("L", (width, height), bytes(out))


def _interpolate_gradient_color(
    t: float,
    stops: list[tuple[float, tuple[int, int, int]]],
) -> tuple[int, int, int]:
    """Evaluate a multi-stop RGB gradient at normalized position t in [0, 1]."""
    if t <= stops[0][0]:
        return stops[0][1]
    if t >= stops[-1][0]:
        return stops[-1][1]
    for idx in range(len(stops) - 1):
        p0, c0 = stops[idx]
        p1, c1 = stops[idx + 1]
        if p0 <= t <= p1:
            span = max(1e-6, p1 - p0)
            frac = (t - p0) / span
            return (
                int(round(c0[0] + (c1[0] - c0[0]) * frac)),
                int(round(c0[1] + (c1[1] - c0[1]) * frac)),
                int(round(c0[2] + (c1[2] - c0[2]) * frac)),
            )
    return stops[-1][1]


def _make_vertical_gradient_rgb(
    width: int,
    height: int,
    y_top: float,
    y_bottom: float,
    stops: list[tuple[float, tuple[int, int, int]]],
) -> Any:
    """Create a vertical multi-stop gradient RGB image spanning [y_top, y_bottom]."""
    strip = Image.new("RGB", (1, height))
    span = max(1.0, y_bottom - y_top)
    col_pixels = [
        _interpolate_gradient_color(max(0.0, min(1.0, (y - y_top) / span)), stops)
        for y in range(height)
    ]
    strip.putdata(col_pixels)
    return strip.resize((width, height), Image.Resampling.NEAREST)


def _composite_centered_x(canvas: Any, layer: Any) -> None:
    """Alpha-composite layer onto canvas horizontally centered without out-of-bounds errors."""
    cw, ch = canvas.size
    lw, lh = layer.size
    if lw <= cw:
        canvas.alpha_composite(layer, dest=((cw - lw) // 2, 0))
    else:
        crop_x = (lw - cw) // 2
        cropped = layer.crop((crop_x, 0, crop_x + cw, min(ch, lh)))
        canvas.alpha_composite(cropped, dest=(0, 0))


def _render_mask_styled_line(
    buf_size: tuple[int, int],
    mask_outer: Any,
    mask_inner: Any,
    fill_stops: Optional[list[tuple[float, tuple[int, int, int]]]],
    solid_fill_rgb: Optional[tuple[int, int, int]],
    stroke_stops: list[tuple[float, tuple[int, int, int]]],
    shadow_offset: tuple[int, int],
    shadow_blur: float,
    shadow_opacity: float = 0.48,
    white_outer_glow: bool = False,
    horiz_scale: float = 1.0,
) -> Any:
    """Render shadow/glow + gradient stroke + fill for a single text line and apply horiz_scale."""
    width, height = buf_size
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    bbox = mask_outer.getbbox()
    if bbox is None:
        return layer
    y_top, y_bottom = float(bbox[1]), float(bbox[3])

    # 1. Optional soft white outer glow directly behind Line 2 (VA:)
    if white_outer_glow:
        dilated = mask_outer.filter(ImageFilter.MaxFilter(size=5))
        glow_mask = dilated.filter(ImageFilter.GaussianBlur(radius=6.0))
        glow_mask = glow_mask.point(lambda a: int(round(a * (225.0 / 255.0))))
        glow_layer = Image.new("RGBA", (width, height), (255, 255, 255, 0))
        glow_layer.putalpha(glow_mask)
        layer.alpha_composite(glow_layer)
    elif shadow_opacity > 0.0:
        # Soft neutral gray drop shadow for Line 1
        shadow_mask = Image.new("L", (width, height), 0)
        shadow_mask.paste(mask_outer, shadow_offset)
        if shadow_blur > 0.0:
            shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(radius=shadow_blur))
        shadow_mask = shadow_mask.point(lambda a: int(round(a * shadow_opacity)))
        shadow_layer = Image.new("RGBA", (width, height), (36, 36, 40, 0))
        shadow_layer.putalpha(shadow_mask)
        layer.alpha_composite(shadow_layer)

    # 2. Vertical gradient stroke
    stroke_rgb = _make_vertical_gradient_rgb(width, height, y_top, y_bottom, stroke_stops)
    stroke_layer = stroke_rgb.convert("RGBA")
    stroke_layer.putalpha(mask_outer)
    layer.alpha_composite(stroke_layer)

    # 3. Glossy vertical gradient fill (Line 1) or pure white fill (Line 2)
    inner_bbox = mask_inner.getbbox()
    if inner_bbox is not None:
        if fill_stops is not None:
            fill_rgb = _make_vertical_gradient_rgb(
                width, height, float(inner_bbox[1]), float(inner_bbox[3]), fill_stops
            )
            fill_layer = fill_rgb.convert("RGBA")
        else:
            rgb = solid_fill_rgb or (255, 255, 255)
            fill_layer = Image.new("RGBA", (width, height), (rgb[0], rgb[1], rgb[2], 0))
        fill_layer.putalpha(mask_inner)
        layer.alpha_composite(fill_layer)

    if horiz_scale < 0.999:
        scaled_w = max(1, int(round(width * horiz_scale)))
        layer = layer.resize((scaled_w, height), Image.Resampling.LANCZOS)

    return layer


# Empirically sampled official Crunchyroll GOLDEN & PINK vertical gradient stops
DRAFT_GOLDEN_FILL_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (255, 255, 255)),
    (0.24, (255, 246, 214)),
    (0.52, (253, 224, 140)),
    (0.84, (252, 198, 106)),
    (1.00, (240, 180, 92)),
]
DRAFT_GOLDEN_STROKE_L1_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (204, 138, 34)),
    (0.35, (194, 134, 29)),
    (0.68, (150, 105, 26)),
    (1.00, (108, 76, 24)),
]
DRAFT_GOLDEN_STROKE_L2_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (201, 133, 38)),
    (0.45, (148, 102, 34)),
    (1.00, (108, 75, 24)),
]
DRAFT_PINK_FILL_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (255, 255, 255)),
    (0.26, (255, 243, 250)),
    (0.55, (255, 212, 232)),
    (0.85, (255, 184, 216)),
    (1.00, (249, 152, 196)),
]
DRAFT_PINK_STROKE_L1_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (238, 96, 156)),
    (0.45, (226, 106, 157)),
    (0.75, (212, 100, 150)),
    (1.00, (198, 94, 144)),
]
DRAFT_PINK_STROKE_L2_STOPS: list[tuple[float, tuple[int, int, int]]] = [
    (0.00, (234, 106, 157)),
    (0.50, (204, 85, 136)),
    (1.00, (186, 66, 118)),
]


def _solve_font_size_for_cap_height(
    draw: Any,
    font_path: Path,
    target_cap_h: float,
    min_size: int = 14,
) -> int:
    """Return an even font point size whose rendered 'H' cap-height matches target_cap_h."""
    probe_font = ImageFont.truetype(str(font_path), 100)
    b_cap = draw.textbbox((0, 0), "H", font=probe_font, stroke_width=0, anchor="ls")
    cap_ratio = max(0.35, (b_cap[3] - b_cap[1]) / 100.0)
    size = max(min_size, int(round(target_cap_h / cap_ratio)))
    return max(min_size, size - (size % 2))


def _measure_line1(
    draw: Any,
    main_part: str,
    tag_part: str,
    font_path: Path,
    size1: int,
) -> dict[str, Any]:
    """Measure Line 1 anchored on baseline ('ls'), with baseline-aligned inline collab tag."""
    font_main = ImageFont.truetype(str(font_path), size1)
    b_cap = draw.textbbox((0, 0), "H", font=font_main, stroke_width=0, anchor="ls")
    cap_h = b_cap[3] - b_cap[1]
    stroke_main = max(5, int(round(cap_h * 0.090)))
    b_main = draw.textbbox((0, 0), main_part, font=font_main, stroke_width=stroke_main, anchor="ls")
    w_main = b_main[2] - b_main[0]
    h_main = b_main[3] - b_main[1]

    if tag_part:
        size_tag = max(14, int(round(size1 * 0.76)))
        font_tag = ImageFont.truetype(str(font_path), size_tag)
        b_tag_cap = draw.textbbox((0, 0), "H", font=font_tag, stroke_width=0, anchor="ls")
        tag_cap_h = b_tag_cap[3] - b_tag_cap[1]
        stroke_tag = max(4, int(round(tag_cap_h * 0.090)))
        b_tag = draw.textbbox((0, 0), tag_part, font=font_tag, stroke_width=stroke_tag, anchor="ls")
        w_tag = b_tag[2] - b_tag[0]
        h_tag = b_tag[3] - b_tag[1]
        inline_gap = max(6, int(round(size1 * 0.085)))
        total_w = w_main + inline_gap + w_tag
        # Center inline collab tag inside Line 1 cap box, clamped so parentheses never dip below baseline stroke
        cap_mid = (-cap_h) / 2.0
        tag_mid_dy = cap_mid - (b_tag[1] + b_tag[3]) / 2.0
        tag_dy = min(float(stroke_main - b_tag[3]), tag_mid_dy)
        top_rel = min(float(b_main[1]), b_tag[1] + tag_dy)
        bot_rel = max(float(b_main[3]), b_tag[3] + tag_dy)
    else:
        font_tag = None
        stroke_tag = 0
        b_tag = (0, 0, 0, 0)
        w_tag = 0
        h_tag = 0
        inline_gap = 0
        tag_dy = 0.0
        total_w = w_main
        top_rel = float(b_main[1])
        bot_rel = float(b_main[3])

    return {
        "font_main": font_main,
        "stroke_main": stroke_main,
        "b_main": b_main,
        "w_main": w_main,
        "h_main": h_main,
        "cap_h": cap_h,
        "font_tag": font_tag,
        "stroke_tag": stroke_tag,
        "b_tag": b_tag,
        "w_tag": w_tag,
        "h_tag": h_tag,
        "inline_gap": inline_gap,
        "tag_dy": tag_dy,
        "total_w": total_w,
        "top_rel": top_rel,
        "bot_rel": bot_rel,
        "total_h": int(round(bot_rel - top_rel)),
    }


def _measure_line2(
    draw: Any,
    line2: str,
    font_path: Path,
    size2: int,
) -> dict[str, Any]:
    """Measure Line 2 ('VA: ...') anchored on baseline ('ls') with cap-height-scaled stroke."""
    font2 = ImageFont.truetype(str(font_path), size2)
    b_cap = draw.textbbox((0, 0), "H", font=font2, stroke_width=0, anchor="ls")
    cap_h = b_cap[3] - b_cap[1]
    stroke2 = max(4, int(round(cap_h * 0.19)))
    b2 = draw.textbbox((0, 0), line2, font=font2, stroke_width=stroke2, anchor="ls")
    return {
        "font": font2,
        "stroke": stroke2,
        "bbox": b2,
        "w": b2[2] - b2[0],
        "h": b2[3] - b2[1],
        "cap_h": cap_h,
    }


def render_draft_png(
    text: str,
    width: int,
    height: int,
    style: str,
    font_path: Path,
    dst_path: Path,
    va_text: str = "",
) -> None:
    """Render a 2x-supersampled Crunchyroll-style two-line (Name + VA:) draft PNG."""
    if not PIL_AVAILABLE:
        raise RuntimeError("Pillow is required for --render-drafts. Install with: pip install Pillow")
    if not font_path.is_file():
        raise FileNotFoundError(f"Font file not found: {font_path}")

    scale = 2
    hi_w = width * scale
    hi_h = height * scale
    base_horiz_scale = 1.0

    canvas = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
    measure = ImageDraw.Draw(canvas)

    line1 = (text or "").strip() or "Unknown"
    line2 = f"VA: {va_text.strip()}" if va_text and va_text.strip() else ""

    # Detect inline parenthetical collab tag (e.g. "Maho (GuP)", "Rin (IM@S CG)")
    tag_match = PAREN_SUFFIX_RE.search(line1)
    if tag_match and line1[: tag_match.start()].strip():
        main_part = line1[: tag_match.start()].strip()
        tag_part = f"({tag_match.group(1).strip()})"
    else:
        main_part = line1
        tag_part = ""

    if style == STYLE_PINK:
        fill_stops = DRAFT_PINK_FILL_STOPS
        stroke_l1_stops = DRAFT_PINK_STROKE_L1_STOPS
        stroke_l2_stops = DRAFT_PINK_STROKE_L2_STOPS
    else:
        fill_stops = DRAFT_GOLDEN_FILL_STOPS
        stroke_l1_stops = DRAFT_GOLDEN_STROKE_L1_STOPS
        stroke_l2_stops = DRAFT_GOLDEN_STROKE_L2_STOPS

    # Round 6A: lock Line 1 inner cap-height (~52px at 1x) at natural 1.0x width, squeezing width only when needed
    max_w1 = int(hi_w * (0.93 if width <= 256 else 0.94))
    min_squeeze1 = 0.74
    size1 = _solve_font_size_for_cap_height(measure, font_path, hi_h * 0.40625, min_size=28)
    m1 = _measure_line1(measure, main_part, tag_part, font_path, size1)
    while size1 > 24:
        if m1["total_w"] * base_horiz_scale * min_squeeze1 <= max_w1:
            break
        size1 -= 2
        m1 = _measure_line1(measure, main_part, tag_part, font_path, size1)
    eff_w1 = m1["total_w"] * base_horiz_scale
    horiz_scale1 = base_horiz_scale * min(1.0, max_w1 / max(1.0, eff_w1))

    min_top1 = max(7.0, hi_h * 0.028)

    if line2:
        max_w2 = int(hi_w * (0.93 if width <= 256 else 0.94))
        min_squeeze2 = 0.72
        target_cap2 = min(hi_h * 0.15625, m1["cap_h"] * 0.39)
        size2 = _solve_font_size_for_cap_height(measure, font_path, target_cap2, min_size=18)
        m2 = _measure_line2(measure, line2, font_path, size2)
        while size2 > 16:
            if m2["w"] * base_horiz_scale * min_squeeze2 <= max_w2:
                break
            size2 -= 2
            m2 = _measure_line2(measure, line2, font_path, size2)

        # Baseline-anchored Crunchyroll vertical grid matching Image 4 (L1 ~3..64px, L2 ~83..113px)
        baseline_y1 = float(int(round(hi_h * 0.468)))
        if baseline_y1 + m1["top_rel"] < min_top1:
            baseline_y1 = min_top1 - m1["top_rel"]

        min_gap = max(10.0, hi_h * 0.040)
        max_bot2 = hi_h - max(12.0, hi_h * 0.048)

        def _place_line2(cur_m2: dict[str, Any]) -> tuple[float, float]:
            b2_cur = cur_m2["bbox"]
            y1 = baseline_y1
            y2 = hi_h * 0.655 + cur_m2["stroke"] + cur_m2["cap_h"]
            if y2 + b2_cur[3] > max_bot2:
                y2 = max_bot2 - b2_cur[3]
            l1_bot = y1 + m1["bot_rel"]
            l2_top = y2 + b2_cur[1]
            if l2_top - l1_bot < min_gap:
                deficit = min_gap - (l2_top - l1_bot)
                push_down = min(deficit, max(0.0, max_bot2 - (y2 + b2_cur[3])))
                y2 += push_down
                deficit -= push_down
                if deficit > 0:
                    push_up = min(deficit, max(0.0, (y1 + m1["top_rel"]) - min_top1))
                    y1 -= push_up
            return y1, y2

        baseline_y1_adj, baseline_y2 = _place_line2(m2)
        while (baseline_y2 + m2["bbox"][1]) - (baseline_y1_adj + m1["bot_rel"]) < min_gap and size2 > 18:
            size2 -= 2
            m2 = _measure_line2(measure, line2, font_path, size2)
            baseline_y1_adj, baseline_y2 = _place_line2(m2)
        baseline_y1 = baseline_y1_adj

        eff_w2 = m2["w"] * base_horiz_scale
        horiz_scale2 = base_horiz_scale * min(1.0, max_w2 / max(1.0, eff_w2))

        # Build Line 1 masks on a wide-enough buffer so horizontal scaling never clips
        buf_w1 = max(hi_w, int(m1["total_w"]) + 80)
        mask1_outer = Image.new("L", (buf_w1, hi_h), 0)
        mask1_inner = Image.new("L", (buf_w1, hi_h), 0)
        d1_out = ImageDraw.Draw(mask1_outer)
        d1_in = ImageDraw.Draw(mask1_inner)

        start_x1 = (buf_w1 - m1["total_w"]) / 2.0
        main_pos = (start_x1 - m1["b_main"][0], baseline_y1)
        d1_out.text(
            main_pos,
            main_part,
            font=m1["font_main"],
            fill=255,
            stroke_width=m1["stroke_main"],
            stroke_fill=255,
            anchor="ls",
        )
        d1_in.text(main_pos, main_part, font=m1["font_main"], fill=255, stroke_width=0, anchor="ls")

        if tag_part and m1["font_tag"] is not None:
            tag_x = start_x1 + m1["w_main"] + m1["inline_gap"] - m1["b_tag"][0]
            tag_y = baseline_y1 + m1["tag_dy"]
            d1_out.text(
                (tag_x, tag_y),
                tag_part,
                font=m1["font_tag"],
                fill=255,
                stroke_width=m1["stroke_tag"],
                stroke_fill=255,
                anchor="ls",
            )
            d1_in.text((tag_x, tag_y), tag_part, font=m1["font_tag"], fill=255, stroke_width=0, anchor="ls")

        line1_layer = _render_mask_styled_line(
            buf_size=(buf_w1, hi_h),
            mask_outer=mask1_outer,
            mask_inner=mask1_inner,
            fill_stops=fill_stops,
            solid_fill_rgb=None,
            stroke_stops=stroke_l1_stops,
            shadow_offset=(2, 4),
            shadow_blur=2.8,
            shadow_opacity=0.45,
            white_outer_glow=False,
            horiz_scale=horiz_scale1,
        )

        # Build Line 2 masks (pure white fill + Crunchyroll gradient stroke + wide edge-feathered white cloud halo)
        w2 = m2["w"]
        b2 = m2["bbox"]
        buf_w2 = max(hi_w, w2 + 120)
        mask2_outer = Image.new("L", (buf_w2, hi_h), 0)
        mask2_inner = Image.new("L", (buf_w2, hi_h), 0)
        d2_out = ImageDraw.Draw(mask2_outer)
        d2_in = ImageDraw.Draw(mask2_inner)
        pos2 = ((buf_w2 - w2) / 2.0 - b2[0], baseline_y2)
        d2_out.text(
            pos2,
            line2,
            font=m2["font"],
            fill=255,
            stroke_width=m2["stroke"],
            stroke_fill=255,
            anchor="ls",
        )
        d2_in.text(pos2, line2, font=m2["font"], fill=255, stroke_width=0, anchor="ls")

        glow_canvas = Image.new("RGBA", (hi_w, hi_h), (0, 0, 0, 0))
        dilated = mask2_outer.filter(ImageFilter.MaxFilter(size=9))
        glow_mask = dilated.filter(ImageFilter.GaussianBlur(radius=10.5))
        glow_mask = glow_mask.point(lambda a: min(255, int(round(a * (175.0 / 255.0)))))
        glow_layer = Image.new("RGBA", (buf_w2, hi_h), (255, 255, 255, 0))
        glow_layer.putalpha(glow_mask)
        if horiz_scale2 < 0.999:
            glow_layer = glow_layer.resize(
                (max(1, int(round(buf_w2 * horiz_scale2))), hi_h),
                Image.Resampling.LANCZOS,
            )
        _composite_centered_x(glow_canvas, glow_layer)
        glow_canvas.putalpha(_apply_edge_feather(glow_canvas.getchannel("A"), margin_px=4, ramp_px=10))

        line2_layer = _render_mask_styled_line(
            buf_size=(buf_w2, hi_h),
            mask_outer=mask2_outer,
            mask_inner=mask2_inner,
            fill_stops=None,
            solid_fill_rgb=(255, 255, 255),
            stroke_stops=stroke_l2_stops,
            shadow_offset=(0, 0),
            shadow_blur=0.0,
            shadow_opacity=0.0,
            white_outer_glow=False,
            horiz_scale=horiz_scale2,
        )

        # Composite order: L2 luminous white halo (back) -> L1 Character Name -> L2 crisp VA: text
        canvas.alpha_composite(glow_canvas)
        _composite_centered_x(canvas, line1_layer)
        _composite_centered_x(canvas, line2_layer)
    else:
        buf_w1 = max(hi_w, int(m1["total_w"]) + 80)
        mask1_outer = Image.new("L", (buf_w1, hi_h), 0)
        mask1_inner = Image.new("L", (buf_w1, hi_h), 0)
        d1_out = ImageDraw.Draw(mask1_outer)
        d1_in = ImageDraw.Draw(mask1_inner)

        start_x1 = (buf_w1 - m1["total_w"]) / 2.0
        baseline_y1 = (hi_h - (m1["top_rel"] + m1["bot_rel"])) / 2.0 - hi_h * 0.01
        baseline_y1 = max(min_top1 - m1["top_rel"], min(hi_h - min_top1 - m1["bot_rel"], baseline_y1))
        main_pos = (start_x1 - m1["b_main"][0], baseline_y1)
        d1_out.text(
            main_pos,
            main_part,
            font=m1["font_main"],
            fill=255,
            stroke_width=m1["stroke_main"],
            stroke_fill=255,
            anchor="ls",
        )
        d1_in.text(main_pos, main_part, font=m1["font_main"], fill=255, stroke_width=0, anchor="ls")

        if tag_part and m1["font_tag"] is not None:
            tag_x = start_x1 + m1["w_main"] + m1["inline_gap"] - m1["b_tag"][0]
            tag_y = baseline_y1 + m1["tag_dy"]
            d1_out.text(
                (tag_x, tag_y),
                tag_part,
                font=m1["font_tag"],
                fill=255,
                stroke_width=m1["stroke_tag"],
                stroke_fill=255,
                anchor="ls",
            )
            d1_in.text((tag_x, tag_y), tag_part, font=m1["font_tag"], fill=255, stroke_width=0, anchor="ls")

        line1_layer = _render_mask_styled_line(
            buf_size=(buf_w1, hi_h),
            mask_outer=mask1_outer,
            mask_inner=mask1_inner,
            fill_stops=fill_stops,
            solid_fill_rgb=None,
            stroke_stops=stroke_l1_stops,
            shadow_offset=(2, 4),
            shadow_blur=2.8,
            shadow_opacity=0.45,
            white_outer_glow=False,
            horiz_scale=horiz_scale1,
        )
        _composite_centered_x(canvas, line1_layer)

    final_img = canvas.resize((width, height), Image.Resampling.LANCZOS)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(dst_path, format="PNG")


def filter_voice_compatible_templates(
    candidates: list[AssetInfo],
    target_voice_jp: str,
    db_records: dict[int, UnitRecord],
) -> list[AssetInfo]:
    """Structural VA-parity guardrail: reject EN templates whose non-empty voice_jp differs."""
    compatible: list[AssetInfo] = []
    for asset in candidates:
        src_rec = db_records.get(asset.texture_id)
        src_voice = src_rec.voice_jp if src_rec is not None else ""
        if voices_conflict(src_voice, target_voice_jp):
            continue
        compatible.append(asset)
    return compatible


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


def _clean_directory(path: Path) -> None:
    """Remove a generated/staging directory if it exists so re-runs stay idempotent."""
    if path.exists():
        shutil.rmtree(path)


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
    excluded_draft_ids: set[int],
    draft_font_used: Optional[Path] = None,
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
        "source_en_voice_jp",
        "output_path",
        "applied",
        "recolored",
        "draft_rendered",
        "padded",
        "padding_offset",
        "voice_jp",
        "voice_en",
        "missing_master_path",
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
                    "source_en_voice_jp": dec.source_en_voice_jp,
                    "output_path": str(dec.output_path) if dec.output_path else "",
                    "applied": dec.applied,
                    "recolored": dec.recolored,
                    "draft_rendered": dec.draft_rendered,
                    "padded": dec.padded,
                    "padding_offset": dec.padding_offset,
                    "voice_jp": dec.voice_jp,
                    "voice_en": dec.voice_en,
                    "missing_master_path": str(dec.missing_master_path) if dec.missing_master_path else "",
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
            "voice_en",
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
                    "voice_en": group[0].voice_en,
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
    padded_exact_count = sum(1 for d in decisions if d.bucket == BUCKET_EXACT_MATCH and d.padded)
    padded_recolor_count = sum(1 for d in decisions if d.bucket == BUCKET_NEEDS_RECOLOR and d.padded)
    missing_copied_count = sum(1 for d in decisions if d.missing_master_path is not None)
    new_folder_count = sum(1 for d in decisions if d.in_new_folder)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    excluded_label = ", ".join(str(i) for i in sorted(excluded_draft_ids)) if excluded_draft_ids else "none"
    lines = [
        "# Name Texture Localization Coverage Report",
        "",
        f"- Generated: `{timestamp}`",
        f"- Mode: `{'APPLY' if apply_changes else 'DRY-RUN'}`",
        f"- Pillow available: `{PIL_AVAILABLE}`",
        f"- Total JP datamined textures scanned: **{len(decisions)}**",
        (
            f"- Recolor 2D `(V, S)` LUT (`{calibration.v_bins}x{calibration.s_bins}`): "
            f"**{calibration.aligned_pair_count}/{calibration.pair_count}** pixel-aligned Crunchyroll pairs "
            f"(populated bins: P->G `{calibration.populated_p2g_bins}`, G->P `{calibration.populated_g2p_bins}`)"
        ),
        (
            f"- Canvas padding (`256x128 -> 512x128` at `(128, 0)`): "
            f"**{padded_exact_count + padded_recolor_count}** total "
            f"({padded_exact_count} same-style in `Generated/`, {padded_recolor_count} recolored in `Needs_Review_Recolored/`)"
        ),
        (
            f"- Draft renderer: **{draft_count}** rendered into `reports/Draft_Rendered/` "
            f"(excluded IDs: `{excluded_label}`; font: `{draft_font_used.name if draft_font_used else 'none'}`)"
        ),
        "",
        "## Triage Summary",
        "",
        "| Bucket | Count | Action / Destination |",
        "|---|---:|---|",
        f"| `{BUCKET_EXISTING}` | {counts[BUCKET_EXISTING]} | Preserved untouched in active EN Name tree |",
        f"| `{BUCKET_EXACT_MATCH}` | {counts[BUCKET_EXACT_MATCH]} | Byte-for-byte copy or transparent pad to `Generated/<Character>/` ({applied_count} written; {padded_exact_count} padded) |",
        f"| `{BUCKET_NEEDS_RECOLOR}` | {counts[BUCKET_NEEDS_RECOLOR]} | 2D LUT recolor to `_work/name_localization/Needs_Review_Recolored/` ({recolored_count} generated; {padded_recolor_count} padded) |",
        f"| `{BUCKET_MISSING_MASTER}` | {counts[BUCKET_MISSING_MASTER]} | Copied to `reports/Missing_Masters/` ({missing_copied_count}) & grouped in `missing_masters.csv` ({len(grouped_missing)} unique masters; {draft_count} drafts rendered) |",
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
            "1. Open `gallery.html` or the PNG contact sheets in `reports/previews/` to review exact matches, padded canvases, 2D-LUT recolors, and two-line rendered drafts.",
            "2. Run with `--apply` to write verified `EXACT_MATCH` files into `src/BepInEx/Translation/en/Other/Alpha/Name/Generated/`.",
            "3. Inspect `_work/name_localization/Needs_Review_Recolored/` and `reports/Draft_Rendered/`, remove any rejected files, then run `promote --apply` to move approved files into `Custom/` and fan them out to matching alts in `Generated/`.",
            "4. Use `reports/Missing_Masters/` and `missing_masters.csv` to craft hand-made masters for remaining missing characters.",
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
        if dec.draft_rendered and dec.output_path and dec.output_path.exists():
            en_label = "Draft Rendered"
        elif dec.output_path and dec.output_path.exists():
            en_label = "Staged / Output"
        else:
            en_label = "EN Reference"
        search_text = (
            f"{dec.texture_id} {dec.unit_name} {dec.base_character} "
            f"{dec.folder_name} {dec.bucket} {dec.voice_en} {'padded' if dec.padded else ''}"
        ).lower()

        en_img_html = (
            f'<img src="{html.escape(en_src)}" alt="EN preview" loading="lazy">'
            if en_src
            else '<div class="empty">No EN asset yet</div>'
        )
        pad_badge = (
            f' | Padded: <code>{html.escape(dec.padding_offset)}</code>'
            if dec.padded
            else ""
        )
        va_badge = f' | VA: <code>{html.escape(dec.voice_en)}</code>' if dec.voice_en else ""
        cards_html.append(
            f"""
            <article class="card" data-bucket="{html.escape(dec.bucket)}" data-padded="{'1' if dec.padded else '0'}" data-draft="{'1' if dec.draft_rendered else '0'}" data-search="{html.escape(search_text)}">
              <header>
                <span class="badge {html.escape(dec.bucket)}">{html.escape(dec.bucket)}</span>
                <strong>{dec.texture_id}</strong> &mdash; {html.escape(dec.unit_name or "(Unmapped)")}
              </header>
              <div class="meta">
                Folder: <code>{html.escape(dec.folder_name)}</code> |
                Style: <code>{html.escape(dec.target_style)}</code> |
                Size: <code>{html.escape(dec.jp_dimensions)}</code>{pad_badge}{va_badge}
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

    padded_total = padded_exact_count + padded_recolor_count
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
    <button data-filter="PADDED">Padded ({padded_total})</button>
    <button data-filter="DRAFT_RENDERED">Draft Rendered ({draft_count})</button>
    <button data-filter="MISSING_MASTER">Missing Master ({counts[BUCKET_MISSING_MASTER]})</button>
    <button data-filter="SPECIAL_STYLE_REVIEW">Special Review ({counts[BUCKET_SPECIAL_STYLE]})</button>
    <button data-filter="EXISTING">Existing ({counts[BUCKET_EXISTING]})</button>
    <input id="search" type="search" placeholder="Filter by ID, character, VA, or folder...">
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
      let matchBucket = activeFilter === 'ALL' || card.dataset.bucket === activeFilter;
      if (activeFilter === 'PADDED') matchBucket = card.dataset.padded === '1';
      if (activeFilter === 'DRAFT_RENDERED') matchBucket = card.dataset.draft === '1';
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
    render_drafts: Optional[bool] = None,
    font_path: Optional[Path] = None,
    include_new_folder: bool = False,
    strict_palette: bool = False,
    pad_canvas: bool = True,
    exclude_draft_ids: Optional[Iterable[int]] = None,
    va_map_path: Optional[Path] = None,
    allow_remote_va_fetch: bool = True,
) -> tuple[list[TriageDecision], dict[str, Path]]:
    """Run idempotent audit, cloning, canvas padding, 2D LUT recoloring, and draft rendering."""
    en_dir = en_root or (repo_root / "src/BepInEx/Translation/en/Other/Alpha/Name")
    staging_dir = work_dir or (repo_root / "_work/name_localization")
    reports_dir = staging_dir / "reports"
    generated_root = en_dir / "Generated"
    recolor_root = staging_dir / "Needs_Review_Recolored"
    missing_masters_root = reports_dir / "Missing_Masters"
    draft_root = reports_dir / "Draft_Rendered"

    if not jp_dir.is_dir():
        raise FileNotFoundError(f"JP datamine directory not found: {jp_dir}")

    effective_render_drafts = bool(recolor) if render_drafts is None else bool(render_drafts)
    excluded_draft_set = (
        set(DEFAULT_EXCLUDED_DRAFT_IDS)
        if exclude_draft_ids is None
        else {int(i) for i in exclude_draft_ids}
    )

    if recolor and not PIL_AVAILABLE:
        raise RuntimeError("--recolor requires Pillow. Install with: pip install Pillow")
    if pad_canvas and apply_changes and not PIL_AVAILABLE:
        raise RuntimeError("Canvas padding with --apply requires Pillow. Install with: pip install Pillow")

    resolved_font: Optional[Path] = None
    if effective_render_drafts:
        if not PIL_AVAILABLE:
            raise RuntimeError("--render-drafts requires Pillow. Install with: pip install Pillow")
        resolved_font = resolve_draft_font(font_path)
        if resolved_font is None:
            raise FileNotFoundError(
                "Could not locate Arial Narrow Bold, Liberation Sans Narrow Bold, or DejaVu Condensed Bold. "
                "Specify a font explicitly with --font <.ttf/.otf>."
            )

    # Idempotent regeneration: ignore pre-existing Generated/ when scanning EN templates
    # and clean stale output/staging directories before regenerating.
    active_by_id, excluded_ids, preferred_folder_map, collab_texture_ids = scan_en_name_tree(
        en_root=en_dir,
        include_new_folder=include_new_folder,
        ignore_generated=True,
    )
    if apply_changes:
        _clean_directory(generated_root)
    if recolor:
        _clean_directory(recolor_root)
    _clean_directory(missing_masters_root)
    _clean_directory(draft_root)

    known_collab_names = detect_known_collab_names(master_db, collab_texture_ids)
    db_records, profile_mismatches = load_master_db(
        db_path=master_db,
        known_collab_names=known_collab_names,
        preferred_folder_map=preferred_folder_map,
    )
    templates_by_char = build_template_index(active_by_id, db_records)
    calibration = calibrate_recolor_profile(templates_by_char)
    va_map = load_va_translation_map(
        repo_root=repo_root,
        va_map_path=va_map_path,
        allow_remote_fetch=allow_remote_va_fetch,
    )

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

        voice_jp = record.voice_jp
        voice_en = translate_va_name(voice_jp, va_map)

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
                    source_en_voice_jp=voice_jp,
                    voice_jp=voice_jp,
                    voice_en=voice_en,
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
                    voice_jp=voice_jp,
                    voice_en=voice_en,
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
                    voice_jp=voice_jp,
                    voice_en=voice_en,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        char_templates = templates_by_char.get(record.character_key, {})
        same_style_candidates = filter_voice_compatible_templates(
            char_templates.get(record.target_style, []),
            voice_jp,
            db_records,
        )
        opposite_style = STYLE_GOLDEN if record.target_style == STYLE_PINK else STYLE_PINK
        opp_style_candidates = filter_voice_compatible_templates(
            char_templates.get(opposite_style, []),
            voice_jp,
            db_records,
        )

        exact_tpl, exact_dim_mismatch = pick_best_template(same_style_candidates, (jp_w, jp_h))
        if exact_tpl is not None:
            src_rec = db_records.get(exact_tpl.texture_id)
            src_voice_jp = src_rec.voice_jp if src_rec is not None else ""
            if voices_conflict(src_voice_jp, voice_jp):
                raise RuntimeError(
                    f"VA-parity guardrail violated on EXACT_MATCH {tex_id}: "
                    f"source {exact_tpl.texture_id} ({src_voice_jp}) != target ({voice_jp})"
                )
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
                    source_en_voice_jp=src_voice_jp,
                    output_path=dest_path,
                    applied=applied,
                    voice_jp=voice_jp,
                    voice_en=voice_en,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if exact_dim_mismatch is not None:
            src_rec = db_records.get(exact_dim_mismatch.texture_id)
            src_voice_jp = src_rec.voice_jp if src_rec is not None else ""
            offset = (
                can_pad_canvas((exact_dim_mismatch.width, exact_dim_mismatch.height), (jp_w, jp_h))
                if pad_canvas
                else None
            )
            if offset is not None:
                if voices_conflict(src_voice_jp, voice_jp):
                    raise RuntimeError(
                        f"VA-parity guardrail violated on padded EXACT_MATCH {tex_id}: "
                        f"source {exact_dim_mismatch.texture_id} ({src_voice_jp}) != target ({voice_jp})"
                    )
                dest_path = generated_root / record.folder_name / jp_path.name
                applied = False
                if apply_changes:
                    pad_png_canvas(
                        src_path=exact_dim_mismatch.path,
                        dst_path=dest_path,
                        target_size=(jp_w, jp_h),
                        offset=offset,
                    )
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
                        reason=(
                            f"Padded same-style ({record.base_character}, {record.target_style}, "
                            f"{exact_dim_mismatch.width}x{exact_dim_mismatch.height} -> {jp_dims} "
                            f"at offset {offset[0]},{offset[1]}) from {exact_dim_mismatch.relative_path}."
                        ),
                        source_en_path=exact_dim_mismatch.path,
                        source_en_style=record.target_style,
                        source_en_voice_jp=src_voice_jp,
                        output_path=dest_path,
                        applied=applied,
                        padded=True,
                        padding_offset=f"{offset[0]},{offset[1]}",
                        voice_jp=voice_jp,
                        voice_en=voice_en,
                        is_collab=record.is_collab,
                        is_duo=record.is_duo,
                        in_new_folder=in_new_folder,
                    )
                )
                continue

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
                    source_en_voice_jp=src_voice_jp,
                    voice_jp=voice_jp,
                    voice_en=voice_en,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        opp_tpl, opp_dim_mismatch = pick_best_template(opp_style_candidates, (jp_w, jp_h))
        if opp_tpl is not None:
            src_rec = db_records.get(opp_tpl.texture_id)
            src_voice_jp = src_rec.voice_jp if src_rec is not None else ""
            if voices_conflict(src_voice_jp, voice_jp):
                raise RuntimeError(
                    f"VA-parity guardrail violated on NEEDS_RECOLOR {tex_id}: "
                    f"source {opp_tpl.texture_id} ({src_voice_jp}) != target ({voice_jp})"
                )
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
                    source_en_voice_jp=src_voice_jp,
                    output_path=staged_path,
                    recolored=did_recolor,
                    voice_jp=voice_jp,
                    voice_en=voice_en,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        if opp_dim_mismatch is not None:
            src_rec = db_records.get(opp_dim_mismatch.texture_id)
            src_voice_jp = src_rec.voice_jp if src_rec is not None else ""
            offset = (
                can_pad_canvas((opp_dim_mismatch.width, opp_dim_mismatch.height), (jp_w, jp_h))
                if pad_canvas
                else None
            )
            if offset is not None:
                if voices_conflict(src_voice_jp, voice_jp):
                    raise RuntimeError(
                        f"VA-parity guardrail violated on padded NEEDS_RECOLOR {tex_id}: "
                        f"source {opp_dim_mismatch.texture_id} ({src_voice_jp}) != target ({voice_jp})"
                    )
                staged_path = recolor_root / record.folder_name / jp_path.name
                did_recolor = False
                if recolor:
                    recolor_png(
                        src_path=opp_dim_mismatch.path,
                        dst_path=staged_path,
                        src_style=opposite_style,
                        dst_style=record.target_style,
                        calibration=calibration,
                        pad_target_size=(jp_w, jp_h),
                        pad_offset=offset,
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
                            f"({opp_dim_mismatch.relative_path}, "
                            f"{opp_dim_mismatch.width}x{opp_dim_mismatch.height}); "
                            f"recolored to {record.target_style} and padded to {jp_dims} "
                            f"at offset {offset[0]},{offset[1]}."
                        ),
                        source_en_path=opp_dim_mismatch.path,
                        source_en_style=opposite_style,
                        source_en_voice_jp=src_voice_jp,
                        output_path=staged_path,
                        recolored=did_recolor,
                        padded=True,
                        padding_offset=f"{offset[0]},{offset[1]}",
                        voice_jp=voice_jp,
                        voice_en=voice_en,
                        is_collab=record.is_collab,
                        is_duo=record.is_duo,
                        in_new_folder=in_new_folder,
                    )
                )
                continue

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
                    source_en_voice_jp=src_voice_jp,
                    voice_jp=voice_jp,
                    voice_en=voice_en,
                    is_collab=record.is_collab,
                    is_duo=record.is_duo,
                    in_new_folder=in_new_folder,
                )
            )
            continue

        # Neither PINK nor GOLDEN exists for this character in EN.
        missing_dest = missing_masters_root / record.folder_name / jp_path.name
        missing_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(jp_path, missing_dest)

        draft_path = draft_root / record.folder_name / jp_path.name
        did_draft = False
        draft_excluded = tex_id in excluded_draft_set
        if effective_render_drafts and resolved_font is not None and not draft_excluded:
            render_draft_png(
                text=format_draft_display_name(record),
                width=jp_w,
                height=jp_h,
                style=record.target_style,
                font_path=resolved_font,
                dst_path=draft_path,
                va_text=voice_en,
            )
            did_draft = True

        reason = "No EN template exists for this character in either style."
        if draft_excluded:
            reason += f" Draft rendering excluded by ID policy ({tex_id})."
        elif did_draft:
            reason += " Two-line draft rendered into reports/Draft_Rendered/."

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
                reason=reason,
                output_path=draft_path if did_draft else None,
                draft_rendered=did_draft,
                voice_jp=voice_jp,
                voice_en=voice_en,
                missing_master_path=missing_dest,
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
        excluded_draft_ids=excluded_draft_set,
        draft_font_used=resolved_font,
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
                if voices_conflict(master_rec.voice_jp, alt_rec.voice_jp):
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
        help="Write EXACT_MATCH clones and padded canvases into Generated/<Character>/.",
    )
    run_p.add_argument(
        "--recolor",
        action="store_true",
        help="Generate 2D LUT Pink <-> Golden recolors in Needs_Review_Recolored/ (also enables drafts unless --no-render-drafts).",
    )
    run_p.add_argument(
        "--render-drafts",
        action="store_true",
        help="Render two-line draft EN PNGs for missing characters into _work/name_localization/reports/Draft_Rendered/.",
    )
    run_p.add_argument(
        "--no-render-drafts",
        action="store_true",
        help="Disable automatic draft rendering even when --recolor is passed.",
    )
    run_p.add_argument("--font", type=Path, default=None, help="Optional .ttf/.otf font override for draft rendering.")
    run_p.add_argument(
        "--no-pad-canvas",
        action="store_true",
        help="Disable automatic transparent canvas padding (256x128 -> 512x128 at offset 128,0).",
    )
    run_p.add_argument(
        "--exclude-draft-ids",
        action="append",
        default=None,
        help="Comma- or space-separated texture IDs excluded from draft rendering (default: 1185).",
    )
    run_p.add_argument(
        "--va-map",
        type=Path,
        default=None,
        help="Optional local path to 2_Voice Actress.txt (defaults to repo file or raw GitHub master fallback).",
    )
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
        help="Staged folder(s) containing approved PNGs. Defaults to Needs_Review_Recolored and reports/Draft_Rendered.",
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
        if args.no_render_drafts:
            render_drafts_opt: Optional[bool] = False
        elif args.render_drafts:
            render_drafts_opt = True
        else:
            render_drafts_opt = None

        exclude_ids = (
            parse_id_list(args.exclude_draft_ids)
            if args.exclude_draft_ids is not None
            else set(DEFAULT_EXCLUDED_DRAFT_IDS)
        )

        decisions, reports = run_pipeline(
            repo_root=args.repo_root,
            master_db=args.master_db,
            jp_dir=args.jp_dir,
            en_root=args.en_root,
            work_dir=args.work_dir,
            apply_changes=args.apply,
            recolor=args.recolor,
            render_drafts=render_drafts_opt,
            font_path=args.font,
            include_new_folder=args.include_new_folder,
            strict_palette=args.strict_palette,
            pad_canvas=not args.no_pad_canvas,
            exclude_draft_ids=exclude_ids,
            va_map_path=args.va_map,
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
            staging_dir / "reports" / "Draft_Rendered",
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
