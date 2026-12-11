#!/usr/bin/env python3
"""Fail-fast safety validation for a real-data Name localization pipeline run."""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

HARD_EXCLUDED_DRAFT_IDS: frozenset[int] = frozenset({1185})
VA_PREFIX_RE = re.compile(r"^(?:CV|VA)\s*[:：]\s*", re.IGNORECASE)


def fail(message: str) -> None:
    raise RuntimeError(message)


def is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"true", "1", "yes"}


def normalize_voice_jp(value: str | None) -> str:
    cleaned = VA_PREFIX_RE.sub("", (value or "").strip())
    return re.sub(r"[\s\u3000]+", "", cleaned).casefold()


def parse_offset(value: str | None) -> tuple[int, int]:
    raw = (value or "").strip()
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        fail(f"Invalid padding_offset format: {raw!r}")
    return int(parts[0]), int(parts[1])


def resolve_path(repo_root: Path, value: str) -> Path:
    if not value:
        fail("A manifest row is missing a required path.")
    path = Path(value)
    return path.resolve() if path.is_absolute() else (repo_root / path).resolve()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dimensions(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        return image.size


def alpha_bytes(path: Path) -> bytes:
    with Image.open(path) as image:
        return image.convert("RGBA").getchannel("A").tobytes()


def verify_padded_image(
    output_path: Path,
    source_path: Path,
    expected_size: tuple[int, int],
    offset: tuple[int, int],
    exact_rgb_center: bool,
    label: str,
) -> None:
    """Verify padded canvas dimensions, center pixel/alpha parity, and strictly transparent borders."""
    dx, dy = offset
    with Image.open(output_path) as out_img, Image.open(source_path) as src_img:
        out_rgba = out_img.convert("RGBA")
        src_rgba = src_img.convert("RGBA")

    if out_rgba.size != expected_size:
        fail(f"Padded dimensions mismatch for {label}: expected {expected_size}, got {out_rgba.size}")

    src_w, src_h = src_rgba.size
    out_w, out_h = out_rgba.size
    if dx < 0 or dy < 0 or dx + src_w > out_w or dy + src_h > out_h:
        fail(f"Padding offset {offset} out of bounds for {label} ({src_rgba.size} -> {out_rgba.size})")

    center_crop = out_rgba.crop((dx, dy, dx + src_w, dy + src_h))
    if exact_rgb_center:
        if center_crop.tobytes() != src_rgba.tobytes():
            fail(f"Padded center RGBA pixels differ from untouched EN template: {label}")
    else:
        if center_crop.getchannel("A").tobytes() != src_rgba.getchannel("A").tobytes():
            fail(f"Padded recolored center alpha differs from source EN template: {label}")

    # Verify all border strips outside the centered artwork are strictly transparent (alpha == 0).
    alpha_ch = out_rgba.getchannel("A")
    border_boxes = [
        (0, 0, dx, out_h),
        (dx + src_w, 0, out_w, out_h),
        (dx, 0, dx + src_w, dy),
        (dx, dy + src_h, dx + src_w, out_h),
    ]
    for box in border_boxes:
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        strip = alpha_ch.crop(box)
        _, hi = strip.getextrema()
        if hi != 0:
            fail(f"Non-transparent border pixel (max alpha={hi}) detected in padded canvas: {label}")


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def verify_protected_paths(repo_root: Path, en_root: Path) -> None:
    protected = [
        en_root / "Crunchyroll",
        en_root / "New folder",
    ]
    for path in protected:
        relative = path.relative_to(repo_root).as_posix()
        result = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=all", "--", relative],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        if result.stdout.strip():
            fail(f"Protected path has changes: {relative}\n{result.stdout}")


def verify_unique_active_filenames(en_root: Path) -> int:
    by_name: dict[str, list[str]] = {}
    for path in en_root.rglob("*.png"):
        relative = path.relative_to(en_root)
        if any(part.casefold() == "new folder" for part in relative.parts[:-1]):
            continue
        key = path.name.casefold()
        by_name.setdefault(key, []).append(relative.as_posix())

    duplicates = {name: paths for name, paths in by_name.items() if len(paths) > 1}
    if duplicates:
        details = "\n".join(f"  {name}: {', '.join(paths)}" for name, paths in sorted(duplicates.items()))
        fail(f"Duplicate active chara_name PNG filenames detected:\n{details}")
    return len(by_name)


def verify_va_parity(rows: list[dict[str, str]]) -> int:
    """Fail if any EXACT_MATCH or NEEDS_RECOLOR pairs conflicting non-empty voice_jp values."""
    checked = 0
    mismatches: list[str] = []
    for row in rows:
        bucket = row.get("bucket", "")
        if bucket not in {"EXACT_MATCH", "NEEDS_RECOLOR"}:
            continue
        target_va = normalize_voice_jp(row.get("voice_jp"))
        source_va = normalize_voice_jp(row.get("source_en_voice_jp"))
        if target_va and source_va:
            checked += 1
            if target_va != source_va:
                mismatches.append(
                    f"  {row.get('filename', '')} ({bucket}, {row.get('unit_name', '')}): "
                    f"source_en_voice_jp={row.get('source_en_voice_jp', '')!r} != "
                    f"target voice_jp={row.get('voice_jp', '')!r} "
                    f"(source={row.get('source_en_path', '')})"
                )
    if mismatches:
        fail("VA-parity mismatch detected between source EN template and target JP unit:\n" + "\n".join(mismatches))
    return checked


def verify_generated(
    repo_root: Path,
    en_root: Path,
    jp_dir: Path,
    rows: list[dict[str, str]],
) -> tuple[int, int]:
    generated_root = (en_root / "Generated").resolve()
    exact_rows = [row for row in rows if row.get("bucket") == "EXACT_MATCH"]
    expected_paths: set[Path] = set()
    padded_count = 0

    for row in exact_rows:
        filename = row.get("filename", "")
        generated = resolve_path(repo_root, row.get("output_path", ""))
        source_en = resolve_path(repo_root, row.get("source_en_path", ""))
        jp = jp_dir / filename
        if generated_root not in generated.parents:
            fail(f"Exact-match output is not under Generated/: {generated}")
        if not generated.is_file() or not source_en.is_file() or not jp.is_file():
            fail(f"Missing exact-match verification input for {filename}.")

        jp_size = dimensions(jp)
        if dimensions(generated) != jp_size:
            fail(f"Generated dimensions differ from JP counterpart: {filename}")

        if is_truthy(row.get("padded")):
            offset = parse_offset(row.get("padding_offset"))
            verify_padded_image(
                output_path=generated,
                source_path=source_en,
                expected_size=jp_size,
                offset=offset,
                exact_rgb_center=True,
                label=filename,
            )
            padded_count += 1
        else:
            if sha256(generated) != sha256(source_en):
                fail(f"Generated SHA-256 differs from EN template: {filename}")

        expected_paths.add(generated)

    actual_paths = {path.resolve() for path in generated_root.rglob("*.png")} if generated_root.exists() else set()
    unexpected = actual_paths - expected_paths
    missing = expected_paths - actual_paths
    if unexpected:
        fail("Generated contains PNGs not recorded as EXACT_MATCH: " + ", ".join(str(p) for p in sorted(unexpected)))
    if missing:
        fail("Manifest exact clones are missing from Generated/: " + ", ".join(str(p) for p in sorted(missing)))
    return len(actual_paths), padded_count


def verify_recolors(
    repo_root: Path,
    work_dir: Path,
    jp_dir: Path,
    rows: list[dict[str, str]],
) -> tuple[int, int]:
    recolor_root = (work_dir / "Needs_Review_Recolored").resolve()
    recolor_rows = [row for row in rows if row.get("bucket") == "NEEDS_RECOLOR"]
    expected_paths: set[Path] = set()
    padded_count = 0

    for row in recolor_rows:
        filename = row.get("filename", "")
        staged = resolve_path(repo_root, row.get("output_path", ""))
        source_en = resolve_path(repo_root, row.get("source_en_path", ""))
        jp = jp_dir / filename
        if recolor_root not in staged.parents:
            fail(f"Recolored output is not staged under Needs_Review_Recolored/: {staged}")
        if not staged.is_file() or not source_en.is_file() or not jp.is_file():
            fail(f"Missing staged recolor, EN source, or JP target for {filename}.")

        jp_size = dimensions(jp)
        if dimensions(staged) != jp_size:
            fail(f"Recolored dimensions differ from JP target: {filename}")

        if is_truthy(row.get("padded")):
            offset = parse_offset(row.get("padding_offset"))
            verify_padded_image(
                output_path=staged,
                source_path=source_en,
                expected_size=jp_size,
                offset=offset,
                exact_rgb_center=False,
                label=filename,
            )
            padded_count += 1
        else:
            if dimensions(staged) != dimensions(source_en):
                fail(f"Recolored dimensions differ from source EN template: {filename}")
            if alpha_bytes(staged) != alpha_bytes(source_en):
                fail(f"Recolored alpha channel differs from source EN template: {filename}")

        expected_paths.add(staged)

    actual_paths = {path.resolve() for path in recolor_root.rglob("*.png")} if recolor_root.exists() else set()
    unexpected = actual_paths - expected_paths
    missing = expected_paths - actual_paths
    if unexpected:
        fail("Staged recolor folder contains unreferenced PNGs: " + ", ".join(str(p) for p in sorted(unexpected)))
    if missing:
        fail("Manifest recolors are missing from staging: " + ", ".join(str(p) for p in sorted(missing)))
    return len(actual_paths), padded_count


def verify_missing_masters(
    repo_root: Path,
    work_dir: Path,
    jp_dir: Path,
    rows: list[dict[str, str]],
) -> int:
    missing_root = (work_dir / "reports/Missing_Masters").resolve()
    missing_rows = [row for row in rows if row.get("bucket") == "MISSING_MASTER"]
    expected_paths: set[Path] = set()

    for row in missing_rows:
        filename = row.get("filename", "")
        copied = resolve_path(repo_root, row.get("missing_master_path", ""))
        jp = jp_dir / filename
        if missing_root not in copied.parents:
            fail(f"Missing-master copy is not under reports/Missing_Masters/: {copied}")
        if not copied.is_file() or not jp.is_file():
            fail(f"Missing-master JP copy not found for {filename}: {copied}")
        if sha256(copied) != sha256(jp):
            fail(f"Missing-master copy SHA-256 differs from JP source: {filename}")
        expected_paths.add(copied)

    actual_paths = {path.resolve() for path in missing_root.rglob("*.png")} if missing_root.exists() else set()
    unexpected = actual_paths - expected_paths
    missing = expected_paths - actual_paths
    if unexpected:
        fail("Missing_Masters contains unreferenced PNGs: " + ", ".join(str(p) for p in sorted(unexpected)))
    if missing:
        fail("Manifest MISSING_MASTER files are missing from Missing_Masters/: " + ", ".join(str(p) for p in sorted(missing)))
    return len(actual_paths)


def verify_draft_rendered(
    repo_root: Path,
    work_dir: Path,
    jp_dir: Path,
    rows: list[dict[str, str]],
) -> int:
    draft_root = (work_dir / "reports/Draft_Rendered").resolve()
    expected_paths: set[Path] = set()

    for row in rows:
        tex_id_raw = (row.get("texture_id") or "").strip()
        tex_id = int(tex_id_raw) if tex_id_raw.isdigit() else -1
        is_draft = is_truthy(row.get("draft_rendered"))

        if tex_id in HARD_EXCLUDED_DRAFT_IDS and is_draft:
            fail(f"Hard-excluded texture ID {tex_id} (Karin) was rendered as a draft in manifest.csv.")

        if not is_draft:
            continue

        filename = row.get("filename", "")
        draft_path = resolve_path(repo_root, row.get("output_path", ""))
        jp = jp_dir / filename
        if draft_root not in draft_path.parents:
            fail(f"Draft output is not under reports/Draft_Rendered/: {draft_path}")
        if not draft_path.is_file() or not jp.is_file():
            fail(f"Missing draft PNG or JP target for {filename}: {draft_path}")
        if dimensions(draft_path) != dimensions(jp):
            fail(f"Draft dimensions differ from JP target: {filename}")
        with Image.open(draft_path) as img:
            _, max_alpha = img.convert("RGBA").getchannel("A").getextrema()
            if max_alpha == 0:
                fail(f"Rendered draft is completely transparent: {filename}")
        expected_paths.add(draft_path)

    actual_paths = {path.resolve() for path in draft_root.rglob("*.png")} if draft_root.exists() else set()
    for excluded_id in HARD_EXCLUDED_DRAFT_IDS:
        forbidden = f"chara_name_{excluded_id}.png"
        for path in actual_paths:
            if path.name.casefold() == forbidden:
                fail(f"Forbidden draft texture exists on disk: {path}")

    unexpected = actual_paths - expected_paths
    missing = expected_paths - actual_paths
    if unexpected:
        fail("Draft_Rendered contains unreferenced PNGs: " + ", ".join(str(p) for p in sorted(unexpected)))
    if missing:
        fail("Manifest drafts are missing from Draft_Rendered/: " + ", ".join(str(p) for p in sorted(missing)))
    return len(actual_paths)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--jp-dir", type=Path, required=True)
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    jp_dir = args.jp_dir.resolve()
    en_root = (repo_root / "src/BepInEx/Translation/en/Other/Alpha/Name").resolve()
    work_dir = (repo_root / "_work/name_localization").resolve()
    manifest_path = work_dir / "reports/manifest.csv"

    if not manifest_path.is_file():
        fail(f"Missing pipeline manifest: {manifest_path}")
    rows = read_manifest(manifest_path)
    counts = Counter(row.get("bucket", "") for row in rows)

    verify_protected_paths(repo_root, en_root)
    unique_count = verify_unique_active_filenames(en_root)
    va_checked = verify_va_parity(rows)
    generated_count, padded_gen_count = verify_generated(repo_root, en_root, jp_dir, rows)
    recolor_count, padded_rec_count = verify_recolors(repo_root, work_dir, jp_dir, rows)
    missing_master_count = verify_missing_masters(repo_root, work_dir, jp_dir, rows)
    draft_count = verify_draft_rendered(repo_root, work_dir, jp_dir, rows)

    print("[validate_name_localization] All safety checks passed.")
    print("  Protected Crunchyroll and New folder changes: 0")
    print(f"  Duplicate active filenames: 0 ({unique_count} unique filenames checked)")
    print(f"  VA-parity checks passed: {va_checked} paired EXACT_MATCH/NEEDS_RECOLOR rows")
    print(f"  Generated clones verified: {generated_count} ({padded_gen_count} padded 256x128->512x128)")
    print(f"  Staged recolors verified: {recolor_count} ({padded_rec_count} padded 256x128->512x128)")
    print(f"  Missing-Master JP copies verified: {missing_master_count}")
    print(f"  Draft-rendered PNGs verified: {draft_count} (hard-excluded IDs absent: {sorted(HARD_EXCLUDED_DRAFT_IDS)})")
    print("  Real-data bucket counts:")
    for bucket in ("EXISTING", "EXACT_MATCH", "NEEDS_RECOLOR", "MISSING_MASTER", "SPECIAL_STYLE_REVIEW"):
        print(f"    {bucket}: {counts[bucket]}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"[validate_name_localization] ERROR: {error}", file=sys.stderr)
        raise
