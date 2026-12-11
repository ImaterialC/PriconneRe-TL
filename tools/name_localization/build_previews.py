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


def is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"true", "1", "yes"}


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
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


def _make_checkerboard(size: tuple[int, int], tile: int = 8) -> Image.Image:
    width, height = size
    board = Image.new("RGBA", size, (54, 61, 74, 255))
    draw = ImageDraw.Draw(board)
    alt = (68, 76, 92, 255)
    for y in range(0, height, tile):
        for x in range(0, width, tile):
            if ((x // tile) + (y // tile)) % 2 == 1:
                draw.rectangle((x, y, min(width - 1, x + tile - 1), min(height - 1, y + tile - 1)), fill=alt)
    return board


def make_thumbnail(path: Path, size: tuple[int, int]) -> Image.Image:
    if not path.is_file():
        raise FileNotFoundError(f"Preview input does not exist: {path}")
    with Image.open(path) as source:
        image = source.convert("RGBA")
    image.thumbnail(size, Image.Resampling.LANCZOS)

    canvas = _make_checkerboard(size)
    x = (size[0] - image.width) // 2
    y = (size[1] - image.height) // 2
    canvas.alpha_composite(image, (x, y))
    return canvas.convert("RGB")


def clean_stale_previews(previews_dir: Path) -> None:
    """Remove stale preview sheets before regenerating."""
    if previews_dir.exists():
        shutil.rmtree(previews_dir)
    previews_dir.mkdir(parents=True, exist_ok=True)


def write_contact_sheets(
    entries: list[dict[str, Any]],
    output_prefix: str,
    previews_dir: Path,
    images_per_entry: int,
    rows_per_sheet: int,
) -> list[Path]:
    previews_dir.mkdir(parents=True, exist_ok=True)
    columns = 3
    card_width = 540
    card_height = 228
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
                draw.text((x + 12, y + 31), detail[:106], font=detail_font, fill=(185, 197, 213))

            image_entries = list(entry.get("images", []))
            if not image_entries:
                draw.text((x + 12, y + 104), "No visual items to display.", font=label_font, fill=(185, 197, 213))
                continue

            image_top = y + 60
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


def build_previews(repo_root: Path, jp_dir: Path) -> dict[str, list[Path]]:
    """Build offline JP refs, rewrite gallery.html, and render fresh contact sheets."""
    repo_root = repo_root.resolve()
    jp_dir = jp_dir.resolve()
    reports_dir = repo_root / "_work/name_localization/reports"
    previews_dir = reports_dir / "previews"
    manifest_path = reports_dir / "manifest.csv"
    gallery_path = reports_dir / "gallery.html"

    if not manifest_path.is_file() or not gallery_path.is_file():
        raise FileNotFoundError("Run name_localizer.py before building previews.")

    rows = load_manifest(manifest_path)
    copied_count = copy_jp_references(jp_dir, reports_dir)
    rewrite_gallery_links(gallery_path, copied_count)
    clean_stale_previews(previews_dir)

    recolor_entries: list[dict[str, Any]] = []
    padded_entries: list[dict[str, Any]] = []
    draft_entries: list[dict[str, Any]] = []
    exact_entries: list[dict[str, Any]] = []
    special_entries: list[dict[str, Any]] = []

    for row in rows:
        texture_id = row.get("texture_id", "")
        filename = row.get("filename", "")
        jp_path = jp_dir / filename
        name = row.get("unit_name") or "(Unmapped)"
        padded = is_truthy(row.get("padded"))
        pad_offset = row.get("padding_offset", "")
        voice_en = (row.get("voice_en") or "").strip()
        detail = f"ID {texture_id} | {row.get('jp_dimensions', '')} | {name}"

        if padded:
            source_en = resolve_repo_path(repo_root, row.get("source_en_path", ""))
            padded_out = resolve_repo_path(repo_root, row.get("output_path", ""))
            if source_en.is_file() and padded_out.is_file():
                kind = "Recolored + Padded" if row.get("bucket") == "NEEDS_RECOLOR" else "Same-style Padded"
                padded_entries.append(
                    {
                        "title": f"Padded canvas | {filename}",
                        "detail": f"{detail} | {kind} ({pad_offset})",
                        "images": [
                            ("Original EN", source_en),
                            ("Padded Output", padded_out),
                            ("JP target", jp_path),
                        ],
                    }
                )

        if row.get("bucket") == "NEEDS_RECOLOR":
            source_en = resolve_repo_path(repo_root, row.get("source_en_path", ""))
            recolored_en = resolve_repo_path(repo_root, row.get("output_path", ""))
            if not source_en.is_file() or not recolored_en.is_file():
                raise FileNotFoundError(
                    f"Missing recolor preview input for {filename}: {source_en}, {recolored_en}"
                )
            pad_tag = f" | Padded {pad_offset}" if padded else ""
            recolor_entries.append(
                {
                    "title": f"Recolor review | {filename}",
                    "detail": f"{detail} | {row.get('source_en_style', '')}->{row.get('target_style', '')}{pad_tag}",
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
                pad_tag = f" | Padded {pad_offset}" if padded else ""
                exact_entries.append(
                    {
                        "title": f"Generated exact | {filename}",
                        "detail": f"{detail}{pad_tag}",
                        "images": [("Generated EN", generated), ("JP target", jp_path)],
                    }
                )
        elif row.get("bucket") == "MISSING_MASTER" and is_truthy(row.get("draft_rendered")):
            draft_out = resolve_repo_path(repo_root, row.get("output_path", ""))
            if not draft_out.is_file():
                raise FileNotFoundError(f"Missing rendered draft preview for {filename}: {draft_out}")
            va_tag = f" | VA: {voice_en}" if voice_en else ""
            draft_entries.append(
                {
                    "title": f"Draft rendered | {filename}",
                    "detail": f"{detail} | {row.get('target_style', '')}{va_tag}",
                    "images": [
                        ("Draft Rendered EN", draft_out),
                        ("JP target", jp_path),
                    ],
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
    padded_sheets = write_contact_sheets(
        padded_entries, "padded_canvas_review_sheet", previews_dir, images_per_entry=3, rows_per_sheet=4
    )
    draft_sheets = write_contact_sheets(
        draft_entries, "draft_rendered_sheet", previews_dir, images_per_entry=2, rows_per_sheet=6
    )
    exact_sheets = write_contact_sheets(
        exact_entries, "exact_match_sample_sheet", previews_dir, images_per_entry=2, rows_per_sheet=8
    )
    special_sheets = write_contact_sheets(
        special_entries, "special_style_review_sheet", previews_dir, images_per_entry=1, rows_per_sheet=6
    )

    report_path = reports_dir / "name_coverage_report.md"
    if report_path.is_file():
        existing_md = report_path.read_text(encoding="utf-8")
        marker = "\n## Offline Visual Review Artifacts\n"
        if marker in existing_md:
            existing_md = existing_md.split(marker, 1)[0].rstrip() + "\n"
        artifact_block = (
            "\n## Offline Visual Review Artifacts\n\n"
            f"- Self-contained JP references: {copied_count} PNG files in `jp_ref/`.\n"
            f"- Recolor comparisons: {', '.join(f'`previews/{p.name}`' for p in recolor_sheets)}.\n"
            f"- Padded canvas review: {', '.join(f'`previews/{p.name}`' for p in padded_sheets)}.\n"
            f"- Draft rendered review: {', '.join(f'`previews/{p.name}`' for p in draft_sheets)}.\n"
            f"- Exact-match sample: {', '.join(f'`previews/{p.name}`' for p in exact_sheets)}.\n"
            f"- Special-style review: {', '.join(f'`previews/{p.name}`' for p in special_sheets)}.\n"
        )
        report_path.write_text(existing_md + artifact_block, encoding="utf-8")

    total_sheets = (
        len(recolor_sheets)
        + len(padded_sheets)
        + len(draft_sheets)
        + len(exact_sheets)
        + len(special_sheets)
    )
    print(
        f"[build_previews] Copied {copied_count} JP references and created {total_sheets} contact sheet(s)."
    )
    return {
        "recolor": recolor_sheets,
        "padded": padded_sheets,
        "draft": draft_sheets,
        "exact": exact_sheets,
        "special": special_sheets,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--jp-dir", type=Path, required=True)
    args = parser.parse_args()

    build_previews(repo_root=args.repo_root, jp_dir=args.jp_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
