#!/usr/bin/env python3
"""Fail-fast safety validation for a real-data Name localization pipeline run."""

from __future__ import annotations

import argparse
import csv
import hashlib
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image


def fail(message: str) -> None:
    raise RuntimeError(message)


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


def verify_generated(
    repo_root: Path,
    en_root: Path,
    jp_dir: Path,
    rows: list[dict[str, str]],
) -> int:
    generated_root = (en_root / "Generated").resolve()
    exact_rows = [row for row in rows if row.get("bucket") == "EXACT_MATCH"]
    expected_paths: set[Path] = set()

    for row in exact_rows:
        filename = row.get("filename", "")
        generated = resolve_path(repo_root, row.get("output_path", ""))
        source_en = resolve_path(repo_root, row.get("source_en_path", ""))
        jp = jp_dir / filename
        if generated != (generated_root / filename).resolve() and generated.parent.parent != generated_root:
            # Folder layout is Generated/<Character>/<filename>; reject path escape.
            if generated_root not in generated.parents:
                fail(f"Generated output escaped Generated/: {generated}")
        if generated_root not in generated.parents:
            fail(f"Exact-match output is not under Generated/: {generated}")
        if not generated.is_file() or not source_en.is_file() or not jp.is_file():
            fail(f"Missing exact-match verification input for {filename}.")
        if dimensions(generated) != dimensions(jp):
            fail(f"Generated dimensions differ from JP counterpart: {filename}")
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
    return len(actual_paths)


def verify_recolors(
    repo_root: Path,
    work_dir: Path,
    rows: list[dict[str, str]],
) -> int:
    recolor_root = (work_dir / "Needs_Review_Recolored").resolve()
    recolor_rows = [row for row in rows if row.get("bucket") == "NEEDS_RECOLOR"]
    expected_paths: set[Path] = set()

    for row in recolor_rows:
        filename = row.get("filename", "")
        staged = resolve_path(repo_root, row.get("output_path", ""))
        source_en = resolve_path(repo_root, row.get("source_en_path", ""))
        if recolor_root not in staged.parents:
            fail(f"Recolored output is not staged under Needs_Review_Recolored/: {staged}")
        if not staged.is_file() or not source_en.is_file():
            fail(f"Missing staged recolor or EN source for {filename}.")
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
    generated_count = verify_generated(repo_root, en_root, jp_dir, rows)
    recolor_count = verify_recolors(repo_root, work_dir, rows)

    print("[validate_name_localization] All safety checks passed.")
    print(f"  Protected Crunchyroll and New folder changes: 0")
    print(f"  Duplicate active filenames: 0 ({unique_count} unique filenames checked)")
    print(f"  Generated clones verified: {generated_count}")
    print(f"  Staged recolors verified: {recolor_count}")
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
