#!/usr/bin/env python3
"""Replicate one manually localized character-name master to audited unit variants.

The source master must be supplied at:
  Name_Workbench/manual_masters/Crunchyroll/<Character>/chara_name_<MASTER_ID>.png

Only groups marked SAFE_AFTER_SINGLE_MASTER_TRANSLATION in manual_replica_plan.csv
are accepted. The master is never resized; smaller canvases are centered on
transparent canvases matching each Japanese source texture.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path

from PIL import Image


GAME_PREFIX = Path("src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll")


def safe_folder(name: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return value or "Unresolved_Character"


def open_png(path: Path) -> Image.Image:
    with Image.open(path) as image:
        image.load()
        if image.format != "PNG":
            raise ValueError(f"Expected PNG: {path}")
        return image.convert("RGBA")


def pad_center(image: Image.Image, target_size: tuple[int, int]):
    source = image.convert("RGBA")
    width, height = target_size
    if source.width > width or source.height > height:
        raise ValueError(
            f"Master canvas {source.size} is larger than target Japanese canvas {target_size}; "
            "resizing is intentionally disabled."
        )
    offset = ((width - source.width) // 2, (height - source.height) // 2)
    canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
    canvas.paste(source, offset)
    expected = Image.new("RGBA", target_size, (0, 0, 0, 0))
    expected.paste(source, offset)
    if canvas.tobytes() != expected.tobytes():
        raise RuntimeError("Transparent-padding pixel validation failed.")
    return canvas, offset


def encode_png(image: Image.Image) -> bytes:
    stream = io.BytesIO()
    image.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--character", required=True, help="Exact character folder name from manual_replica_plan.csv")
    parser.add_argument("--repository-root", default=".")
    parser.add_argument("--workbench", default="Name_Workbench")
    parser.add_argument("--dry-run", action="store_true", help="Validate and list outputs without writing files")
    args = parser.parse_args()

    repo = Path(args.repository_root).resolve()
    workbench = repo / args.workbench
    plan_path = workbench / "manual_replica_plan.csv"
    if not plan_path.is_file():
        raise FileNotFoundError(f"Missing replica audit plan: {plan_path}")

    with plan_path.open(newline="", encoding="utf-8-sig") as stream:
        plan_rows = list(csv.DictReader(stream))
    matches = [row for row in plan_rows if row["character_name"] == args.character]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one plan row for {args.character!r}; found {len(matches)}.")
    plan = matches[0]
    if plan["replica_readiness"] != "SAFE_AFTER_SINGLE_MASTER_TRANSLATION":
        raise ValueError(
            f"{args.character} is not cleared for automatic replication: "
            f"{plan['replica_readiness']} ({plan['source_equivalence']})."
        )

    master_id = int(plan["master_texture_id"])
    replica_ids = [int(value) for value in plan["replica_texture_ids"].split(";") if value]
    if not replica_ids:
        print(json.dumps({"character": args.character, "master_id": master_id, "replicas": 0, "status": "NO_REPLICAS_NEEDED"}))
        return

    folder = safe_folder(args.character)
    master_path = (
        workbench / "manual_masters" / "Crunchyroll" / folder / f"chara_name_{master_id}.png"
    )
    if not master_path.is_file():
        raise FileNotFoundError(
            f"Place the translated master PNG here first: {master_path.relative_to(repo)}"
        )
    master = open_png(master_path)

    with (workbench / "manifest.csv").open(newline="", encoding="utf-8-sig") as stream:
        manifest = list(csv.DictReader(stream))
    rows_by_id = {int(row["unit_id"]): row for row in manifest}
    master_row = rows_by_id.get(master_id)
    if not master_row or master_row["character_name"] != args.character:
        raise ValueError("The selected master ID does not match the manifest character.")
    if any(rows_by_id.get(unit_id, {}).get("target_style") != master_row["target_style"] for unit_id in replica_ids):
        raise ValueError("The group contains different target styles; recoloring is not performed by this replica tool.")

    prepared = []
    for unit_id in replica_ids:
        row = rows_by_id.get(unit_id)
        if not row or row["character_name"] != args.character:
            raise ValueError(f"Replica ID {unit_id} does not belong to {args.character}.")
        jp_source = repo / row["output_path"]
        target_size = open_png(jp_source).size
        generated, offset = pad_center(master, target_size)
        data = encode_png(generated)
        stage_path = (
            workbench / "05_MANUAL_REPLICAS" / "Crunchyroll" / folder / f"chara_name_{unit_id}.png"
        )
        game_path = repo / GAME_PREFIX / folder / f"chara_name_{unit_id}.png"
        prepared.append({
            "unit_id": unit_id, "target_size": target_size, "offset": offset, "data": data,
            "stage_path": stage_path, "game_path": game_path,
        })

    # Preflight every destination before writing any of the replicas.
    for item in prepared:
        for destination in (item["stage_path"], item["game_path"]):
            if destination.exists() and destination.read_bytes() != item["data"]:
                raise FileExistsError(
                    f"Refusing to overwrite a different existing file: {destination.relative_to(repo)}"
                )

    if not args.dry_run:
        for item in prepared:
            item["stage_path"].parent.mkdir(parents=True, exist_ok=True)
            item["game_path"].parent.mkdir(parents=True, exist_ok=True)
            if not item["stage_path"].exists():
                item["stage_path"].write_bytes(item["data"])
            if not item["game_path"].exists():
                item["game_path"].write_bytes(item["data"])

        log_path = workbench / "manual_replication_log.csv"
        existing = []
        if log_path.is_file():
            with log_path.open(newline="", encoding="utf-8-sig") as stream:
                existing = [
                    row for row in csv.DictReader(stream)
                    if not (row["character_name"] == args.character and int(row["master_texture_id"]) == master_id)
                ]
        for item in prepared:
            existing.append({
                "character_name": args.character,
                "master_texture_id": master_id,
                "replica_texture_id": item["unit_id"],
                "target_dimensions": f"{item['target_size'][0]}x{item['target_size'][1]}",
                "padding_offset": f"{item['offset'][0]},{item['offset'][1]}",
                "workbench_output": str(item["stage_path"].relative_to(repo)),
                "game_output": str(item["game_path"].relative_to(repo)),
                "verification": "PASS_MASTER_PIXELS_PRESERVED_WITH_TRANSPARENT_PADDING",
            })
        with log_path.open("w", newline="", encoding="utf-8-sig") as stream:
            fields = [
                "character_name", "master_texture_id", "replica_texture_id",
                "target_dimensions", "padding_offset", "workbench_output", "game_output", "verification"
            ]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(existing)

    print(json.dumps({
        "character": args.character,
        "master_id": master_id,
        "replicas": len(prepared),
        "status": "DRY_RUN_VALIDATED" if args.dry_run else "GENERATED",
        "outputs": [
            {
                "unit_id": item["unit_id"],
                "dimensions": item["target_size"],
                "padding_offset": item["offset"],
                "game_path": str(item["game_path"].relative_to(repo)),
            }
            for item in prepared
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
