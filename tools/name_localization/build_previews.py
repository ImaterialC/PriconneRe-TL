#!/usr/bin/env python3
"""Build offline visual review artifacts for the Name localization pipeline."""

from __future__ import annotations

import argparse
import csv
import html
import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


def resolve_repo_path(repo_root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (repo_root / path).resolve()


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def load_manifest(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def copy_jp_references(jp_dir: Path, reports_dir: Path) -> int:
    target_dir = reports_dir / "jp_ref"
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    for source in sorted(jp_dir.glob("chara_name_*.png")):
        if not source.is_file():
            continue
        shutil.copy2(source, target_dir / source.name)
        copied += 1
    if copied == 0:
        raise RuntimeError(f"No JP reference PNGs found in {jp_dir}")
    return copied


def rewrite_gallery_links(gallery_path: Path, copied_count: int) -> None:
    source = gallery_path.read_text(encoding="utf-8")
    pattern = re.compile(r'<img src="([^"]+)" alt="JP source" loading="lazy">')
    seen = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal seen
        filename = Path(match.group(1).replace("\\", "/")).name
        if not re.fullmatch(r"chara_name_\d+\.png", filename, flags=re.IGNORECASE):
            raise RuntimeError(f"Unexpected JP gallery source path: {match.group(1)}")
        seen += 1
        return f'<img src="jp_ref/{html.escape(filename)}" alt="JP source" loading="lazy">'

    rewritten = pattern.sub(replace, source)
    if seen != copied_count:
        raise RuntimeError(
            f"Gallery contains {seen} JP image links, but {copied_count} references were copied."
        )
    if "/tmp/" in rewritten or "Misora-Reference/Datamine/name" in rewritten:
        raise RuntimeError("The offline gallery still contains a temporary JP reference path.")
    gallery_path.write_text(rewritten, encoding="utf-8")


def make_thumbnail(path: Path, size: tuple[int, int]) -> Image.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Preview input does not exist: {path}")
    with Image.open(path) as source:
        image = source.convert("RGBA")
    image.thumbnail(size, Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", size, (238, 241, 245, 255))
    x = (size[0] - image.width) // 2
    y = (size[1] - image.height) // 2
    canvas.alpha_composite(image, (x, y))
    return canvas.convert("RGB")


def write_contact_sheets(
    entries: list[dict[str, Any]],
    output_prefix: str,
    previews_dir: Path,
    images_per_entry: int,
    rows_per_sheet: int,
) -> list[Path]:
    previews_dir.mkdir(parents=True, exist_ok=True)
    columns = 3
    card_width = 520
    card_height = 224
    outer = 18
    gap = 14
    images: list[Path] = []

    if not entries:
        entries = [{"title": "No items in this review bucket.", "images": []}]

    for page_number, offset in enumerate(range(0, len(entries), rows_per_sheet * columns), start=1):
        page_entries = entries[offset : offset + rows_per_sheet * columns]
        row_count = (len(page_entries) + columns - 1) // columns
        sheet_width = outer * 2 + columns * card_width + (columns - 1) * gap
        sheet_height = outer * 2 + row_count * card_height + (row_count - 1) * gap
        sheet = Image.new("RGB", (sheet_width, sheet_height), (29, 34, 43))
        draw = ImageDraw.Draw(sheet)
        title_font = load_font(16)
        label_font = load_font(12)
        detail_font = load_font(11)

        for index, entry in enumerate(page_entries):
            col = index % columns
            row = index // columns
            x = outer + col * (card_width + gap)
            y = outer + row * (card_height + gap)
            draw.rounded_rectangle(
                (x, y, x + card_width, y + card_height),
                radius=10,
                fill=(42, 49, 61),
                outline=(79, 91, 109),
                width=1,
            )
            draw.text((x + 12, y + 9), str(entry["title"])[:76], font=title_font, fill=(245, 247, 250))
            detail = str(entry.get("detail", ""))
            if detail:
                draw.text((x + 12, y + 31), detail[:100], font=detail_font, fill=(185, 197, 213))

            image_entries = list(entry.get("images", []))
            if not image_entries:
                draw.text((x + 12, y + 104), "No visual items to display.", font=label_font, fill=(185, 197, 213))
                continue

            image_top = y + 62
            image_bottom = y + card_height - 12
            image_height = image_bottom - image_top - 20
            slot_width = (card_width - 24 - (images_per_entry - 1) * 8) // images_per_entry
            for image_index in range(images_per_entry):
                slot_x = x + 12 + image_index * (slot_width + 8)
                if image_index >= len(image_entries):
                    continue
                label, image_path = image_entries[image_index]
                draw.text((slot_x, image_top), str(label)[:32], font=label_font, fill=(211, 220, 232))
                thumb = make_thumbnail(Path(image_path), (slot_width, image_height))
                sheet.paste(thumb, (slot_x, image_top + 18))
                draw.rectangle(
                    (slot_x, image_top + 18, slot_x + slot_width - 1, image_top + 18 + image_height - 1),
                    outline=(112, 126, 148),
                    width=1,
                )

        suffix = "" if output_prefix == "exact_match_sample_sheet" else f"_{page_number:03d}"
        output_path = previews_dir / f"{output_prefix}{suffix}.png"
        sheet.save(output_path, format="PNG", optimize=True)
        images.append(output_path)

    return images


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--jp-dir", type=Path, required=True)
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    jp_dir = args.jp_dir.resolve()
    reports_dir = repo_root / "_work/name_localization/reports"
    previews_dir = reports_dir / "previews"
    manifest_path = reports_dir / "manifest.csv"
    gallery_path = reports_dir / "gallery.html"

    if not manifest_path.is_file() or not gallery_path.is_file():
        raise FileNotFoundError("Run name_localizer.py before building previews.")

    rows = load_manifest(manifest_path)
    copied_count = copy_jp_references(jp_dir, reports_dir)
    rewrite_gallery_links(gallery_path, copied_count)

    recolor_entries: list[dict[str, Any]] = []
    exact_entries: list[dict[str, Any]] = []
    special_entries: list[dict[str, Any]] = []

    for row in rows:
        texture_id = row.get("texture_id", "")
        filename = row.get("filename", "")
        jp_path = jp_dir / filename
        name = row.get("unit_name") or "(Unmapped)"
        detail = f"ID {texture_id} | {row.get('jp_dimensions', '')} | {name}"

        if row.get("bucket") == "NEEDS_RECOLOR":
            source_en = resolve_repo_path(repo_root, row.get("source_en_path", ""))
            recolored_en = resolve_repo_path(repo_root, row.get("output_path", ""))
            if not source_en.is_file() or not recolored_en.is_file():
                raise FileNotFoundError(
                    f"Missing recolor preview input for {filename}: {source_en}, {recolored_en}"
                )
            recolor_entries.append(
                {
                    "title": f"Recolor review | {filename}",
                    "detail": detail,
                    "images": [
                        ("Original EN", source_en),
                        ("Recolored EN", recolored_en),
                        ("JP target", jp_path),
                    ],
                }
            )
        elif row.get("bucket") == "EXACT_MATCH":
            generated = resolve_repo_path(repo_root, row.get("output_path", ""))
            if generated.is_file():
                exact_entries.append(
                    {
                        "title": f"Generated exact clone | {filename}",
                        "detail": detail,
                        "images": [("Generated EN", generated), ("JP target", jp_path)],
                    }
                )
        elif row.get("bucket") == "SPECIAL_STYLE_REVIEW":
            special_entries.append(
                {
                    "title": f"Special style review | {filename}",
                    "detail": f"{detail} | {row.get('reason', '')}",
                    "images": [("JP texture", jp_path)],
                }
            )

    exact_entries.sort(key=lambda item: item["title"])
    exact_limit = 24
    if len(exact_entries) > exact_limit:
        step = (len(exact_entries) - 1) / (exact_limit - 1)
        exact_entries = [exact_entries[round(i * step)] for i in range(exact_limit)]

    recolor_sheets = write_contact_sheets(
        recolor_entries, "recolor_review_sheet", previews_dir, images_per_entry=3, rows_per_sheet=4
    )
    exact_sheets = write_contact_sheets(
        exact_entries, "exact_match_sample_sheet", previews_dir, images_per_entry=2, rows_per_sheet=8
    )
    special_sheets = write_contact_sheets(
        special_entries, "special_style_review_sheet", previews_dir, images_per_entry=1, rows_per_sheet=6
    )

    report_path = reports_dir / "name_coverage_report.md"
    with report_path.open("a", encoding="utf-8") as stream:
        stream.write("\n## Offline Visual Review Artifacts\n\n")
        stream.write(f"- Self-contained JP references: {copied_count} PNG files in jp_ref/.\n")
        stream.write("- Recolor comparisons: " + (", ".join(f"previews/{p.name}" for p in recolor_sheets)) + ".\n")
        stream.write("- Exact-match sample: " + (", ".join(f"previews/{p.name}" for p in exact_sheets)) + ".\n")
        stream.write("- Special-style review: " + (", ".join(f"previews/{p.name}" for p in special_sheets)) + ".\n")

    print(f"[build_previews] Copied {copied_count} JP references and created {len(recolor_sheets) + len(exact_sheets) + len(special_sheets)} contact sheet(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
