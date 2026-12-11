#!/usr/bin/env python3
"""Render a manual English Name master over a preserved Japanese source canvas.

The renderer deliberately requires an explicit glyph-removal mask. It never
erases a rectangular text box or silently resizes the source image.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont


def _load_rgba_png(path: Path, label: str) -> Image.Image:
    try:
        with Image.open(path) as image:
            image.load()
            if image.format != "PNG":
                raise ValueError(f"{label} must be a PNG file.")
            if "A" not in image.getbands():
                raise ValueError(f"{label} must contain an alpha channel.")
            return image.convert("RGBA")
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError(f"Unable to read {label} at {path}: {exc}") from exc


def _rgba_mix(first: tuple[int, ...], second: tuple[int, ...], amount: float) -> tuple[int, ...]:
    return tuple(
        max(0, min(255, round(a * (1.0 - amount) + b * amount)))
        for a, b in zip(first, second)
    )


def restore_masked_pixels(
    source: Image.Image,
    erase_mask: Image.Image,
    *,
    threshold: int = 16,
    max_span: int = 256,
) -> Image.Image:
    """Restore masked text pixels by horizontal interpolation.

    A contiguous masked span is reconstructed from the unmasked pixels on
    both sides of the same scanline. This is suitable only where the hidden
    background is locally smooth/continuous (for example, a flat banner).
    It intentionally fails for edge-touching or oversized spans instead of
    guessing. The mask must describe glyph/effect pixels, not a rectangular
    bounding box around the entire text region.
    """
    base = source.convert("RGBA")
    mask = erase_mask.convert("L")
    if base.size != mask.size:
        raise ValueError(
            f"Erase mask size {mask.size} does not match source canvas {base.size}."
        )

    src_pixels = base.load()
    mask_pixels = mask.load()
    output = base.copy()
    out_pixels = output.load()
    width, height = base.size

    for y in range(height):
        x = 0
        while x < width:
            if mask_pixels[x, y] < threshold:
                x += 1
                continue

            start = x
            while x < width and mask_pixels[x, y] >= threshold:
                x += 1
            end = x
            span = end - start

            if start == 0 or end == width:
                raise ValueError(
                    f"Mask span touches a canvas edge at row {y}, x={start}:{end}; "
                    "manual mask review or a different reconstruction method is required."
                )
            if span > max_span:
                raise ValueError(
                    f"Mask span of {span}px exceeds max_span={max_span} at row {y}."
                )

            left = src_pixels[start - 1, y]
            right = src_pixels[end, y]
            denominator = span + 1
            for px in range(start, end):
                amount = (px - start + 1) / denominator
                reconstructed = _rgba_mix(left, right, amount)
                coverage = mask_pixels[px, y] / 255.0
                out_pixels[px, y] = _rgba_mix(src_pixels[px, y], reconstructed, coverage)

    return output


def _resolve_font(font_value: str, recipe_dir: Path, font_size: int) -> ImageFont.ImageFont:
    if font_value == "builtin":
        return ImageFont.load_default()
    font_path = Path(font_value)
    if not font_path.is_absolute():
        font_path = recipe_dir / font_path
    if not font_path.is_file():
        raise FileNotFoundError(f"Font file does not exist: {font_path}")
    return ImageFont.truetype(str(font_path), font_size)


def _solid_mask_layer(
    size: tuple[int, int],
    mask: Image.Image,
    color: tuple[int, int, int],
) -> Image.Image:
    layer = Image.new("RGBA", size, (*color, 255))
    layer.putalpha(mask)
    return layer


def _gradient_mask_layer(
    size: tuple[int, int],
    mask: Image.Image,
    box: tuple[int, int, int, int],
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    x0, y0, x1, y1 = box
    gradient = Image.new("RGBA", size, (0, 0, 0, 0))
    pixels = gradient.load()
    mask_pixels = mask.load()
    span = max(1, y1 - y0 - 1)
    for y in range(max(0, y0), min(height, y1)):
        t = (y - y0) / span
        color = tuple(round(a * (1.0 - t) + b * t) for a, b in zip(top, bottom))
        for x in range(max(0, x0), min(width, x1)):
            if mask_pixels[x, y]:
                pixels[x, y] = (*color, mask_pixels[x, y])
    return gradient


def render_text_layer(
    base: Image.Image,
    layer_spec: dict[str, Any],
    *,
    recipe_dir: Path,
) -> Image.Image:
    """Render one outlined/shadowed text layer, centered in its explicit box."""
    canvas = base.convert("RGBA")
    width, height = canvas.size
    text = str(layer_spec["text"])
    box = tuple(int(v) for v in layer_spec["box"])
    if len(box) != 4:
        raise ValueError("Text box must contain [left, top, right, bottom].")
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError(f"Text box {box} is outside canvas {canvas.size}.")

    font_size = int(layer_spec["font_size"])
    if font_size <= 0:
        raise ValueError("font_size must be positive.")
    font = _resolve_font(str(layer_spec["font"]), recipe_dir, font_size)

    stroke_width = int(layer_spec.get("stroke_width", 0))
    if stroke_width < 0:
        raise ValueError("stroke_width cannot be negative.")

    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    bbox = measure.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    text_width, text_height = bbox[2] - bbox[0], bbox[3] - bbox[1]
    box_width, box_height = x1 - x0, y1 - y0
    if text_width > box_width or text_height > box_height:
        raise ValueError(
            f"Text '{text}' measures {text_width}x{text_height}, which exceeds "
            f"its assigned box {box_width}x{box_height}; choose an explicitly "
            "reviewed font/size instead of silently shrinking it."
        )

    draw_x = x0 + (box_width - text_width) // 2 - bbox[0]
    draw_y = y0 + (box_height - text_height) // 2 - bbox[1]

    fill_mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(fill_mask).text((draw_x, draw_y), text, font=font, fill=255)

    outline_mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(outline_mask).text(
        (draw_x, draw_y),
        text,
        font=font,
        fill=255,
        stroke_width=stroke_width,
        stroke_fill=255,
    )

    shadow_color = ImageColor.getrgb(layer_spec.get("shadow_color", "#000000"))
    shadow_offset = tuple(int(v) for v in layer_spec.get("shadow_offset", [0, 0]))
    if len(shadow_offset) != 2:
        raise ValueError("shadow_offset must contain [x, y].")
    shadow_blur = int(layer_spec.get("shadow_blur", 0))
    if shadow_blur < 0:
        raise ValueError("shadow_blur cannot be negative.")
    if shadow_color != (0, 0, 0) or any(shadow_offset) or shadow_blur:
        shadow_mask = Image.new("L", canvas.size, 0)
        shadow_mask.paste(outline_mask, shadow_offset)
        if shadow_blur:
            shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(shadow_blur))
        canvas = Image.alpha_composite(
            canvas, _solid_mask_layer(canvas.size, shadow_mask, shadow_color)
        )

    stroke_color = ImageColor.getrgb(layer_spec.get("stroke_color", "#000000"))
    if stroke_width:
        canvas = Image.alpha_composite(
            canvas, _solid_mask_layer(canvas.size, outline_mask, stroke_color)
        )

    fill_top = ImageColor.getrgb(layer_spec.get("fill_top", "#FFFFFF"))
    fill_bottom = ImageColor.getrgb(layer_spec.get("fill_bottom", "#FFFFFF"))
    gradient_layer = _gradient_mask_layer(
        canvas.size, fill_mask, box, fill_top, fill_bottom
    )
    return Image.alpha_composite(canvas, gradient_layer)


def render_master(
    source_path: Path,
    recipe_path: Path,
    output_path: Path,
    *,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Render a recipe to a new PNG; never modify the input source."""
    source_path = source_path.resolve()
    recipe_path = recipe_path.resolve()
    output_path = output_path.resolve()

    if source_path == output_path:
        raise ValueError("Output path must not be the source path.")
    if output_path.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing output: {output_path}")

    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    source = _load_rgba_png(source_path, "Source")
    expected = tuple(int(v) for v in recipe["expected_canvas"])
    if expected != source.size:
        raise ValueError(
            f"Recipe expects {expected}, but source canvas is {source.size}; "
            "source resizing is not supported."
        )

    mask_path = Path(recipe["erase_mask"])
    if not mask_path.is_absolute():
        mask_path = recipe_path.parent / mask_path
    with Image.open(mask_path) as mask_image:
        mask_image.load()
        if mask_image.format != "PNG":
            raise ValueError("Erase mask must be a PNG file.")
        erase_mask = mask_image.convert("L")

    if not recipe.get("layers"):
        raise ValueError("Recipe must define at least one English text layer.")
    if erase_mask.getextrema()[1] == 0:
        raise ValueError("Erase mask is empty; refusing to render without reviewed glyph-removal pixels.")

    cleaned = restore_masked_pixels(source, erase_mask)
    result = cleaned
    for layer_spec in recipe["layers"]:
        result = render_text_layer(result, layer_spec, recipe_dir=recipe_path.parent)

    if result.size != source.size:
        raise AssertionError("Renderer changed the source canvas dimensions.")
    if result.mode != "RGBA":
        result = result.convert("RGBA")

    metadata = {
        "source": str(source_path),
        "recipe": str(recipe_path),
        "output": str(output_path),
        "dimensions": f"{result.width}x{result.height}",
        "mode": result.mode,
        "erase_mask_pixels": sum(1 for value in erase_mask.getdata() if value >= 16),
        "layers": len(recipe["layers"]),
        "status": "DRY_RUN_VALIDATED" if dry_run else "RENDERED_UNREVIEWED",
    }
    if not dry_run:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result.save(output_path, format="PNG", optimize=True)
    return metadata


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--recipe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Explicitly allow replacing the output file.")
    args = parser.parse_args(argv)
    print(json.dumps(
        render_master(args.source, args.recipe, args.output, dry_run=args.dry_run, force=args.force),
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
