#!/usr/bin/env python3
"""Stage a translated master for a byte-identical manual source pair.

This handles exact duplicate subgroups inside mixed character groups that the
character-level replica helper correctly refuses. Production integration is
opt-in with --integrate; otherwise output is written only to 05_MANUAL_REPLICAS.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path

from PIL import Image


GAME_PREFIX = Path("src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll")
LOG_FIELDS = [
    "character_name",
    "master_texture_id",
    "replica_texture_id",
    "target_dimensions",
    "padding_offset",
    "workbench_output",
    "game_output",
    "verification",
]


def safe_folder(name: str) -> str:
    forbidden = set('<>:"/\\\\|?*')
    value = "".join("_" if char in forbidden or ord(char) < 32 else char for char in name)
    value = value.strip(" .")
    return value or "Unresolved_Character"


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing required CSV: {path}")
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_sha(data: bytes) -> str:
    header = f"blob {len(data)}\\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def png_size(data: bytes, label: str) -> tuple[int, int]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image.format != "PNG":
                raise ValueError(f"Expected PNG: {label}")
            return image.size
    except Exception as exc:
        raise ValueError(f"Could not read PNG {label}: {exc}") from exc


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master-id", type=int, required=True)
    parser.add_argument("--replica-id", type=int, required=True)
    parser.add_argument("--repository-root", default=".")
    parser.add_argument("--workbench", default="Name_Workbench")
    parser.add_argument("--dry-run", action="store_true", help="Validate and list the output without writing")
    parser.add_argument("--integrate", action="store_true", help="Also write to the game's Crunchyroll folder")
    args = parser.parse_args(argv)

    if args.master_id == args.replica_id:
        parser.error("Master and replica IDs must be different.")

    repo = Path(args.repository_root).resolve()
    workbench = repo / args.workbench
    equivalence_path = workbench / "manual_source_equivalence.csv"
    manifest_path = workbench / "manifest.csv"

    pair_matches = [
        row for row in read_csv(equivalence_path)
        if row.get("master_texture_id") == str(args.master_id)
        and row.get("replica_texture_id") == str(args.replica_id)
    ]
    if len(pair_matches) != 1:
        raise ValueError(
            f"Expected one registered exact-source pair {args.master_id}:{args.replica_id}; "
            f"found {len(pair_matches)}."
        )
    pair = pair_matches[0]
    if pair.get("source_equivalence") != "BYTE_IDENTICAL":
        raise ValueError("The selected source pair is not marked BYTE_IDENTICAL.")
    if pair.get("current_helper_support") != "NO":
        raise ValueError(
            "This helper is only for exact duplicate subgroups not supported by the "
            "character-level helper. Use replicate_manual_variants.py for existing safe groups."
        )

    manifest_rows = read_csv(manifest_path)
    manifest = {row["unit_id"]: row for row in manifest_rows}
    master_row = manifest.get(str(args.master_id))
    replica_row = manifest.get(str(args.replica_id))
    if not master_row or not replica_row:
        raise ValueError("Master or replica ID is missing from manifest.csv.")

    character = pair["character_name"]
    if master_row["character_name"] != character or replica_row["character_name"] != character:
        raise ValueError("The registered pair does not match the manifest character.")
    if master_row["target_style"] != replica_row["target_style"] or master_row["rarity"] != replica_row["rarity"]:
        raise ValueError("The registered pair has a target-style or rarity mismatch.")
    if master_row["output_path"] != pair["master_source_path"]:
        raise ValueError("Master source path does not match manifest.csv.")
    if replica_row["output_path"] != pair["replica_source_path"]:
        raise ValueError("Replica source path does not match manifest.csv.")

    master_source_path = repo / master_row["output_path"]
    replica_source_path = repo / replica_row["output_path"]
    if not master_source_path.is_file() or not replica_source_path.is_file():
        raise FileNotFoundError("One or both Japanese source PNGs are missing.")

    master_source_bytes = master_source_path.read_bytes()
    replica_source_bytes = replica_source_path.read_bytes()
    if sha256(master_source_bytes) != master_row["source_sha256"]:
        raise ValueError("Master Japanese source SHA-256 does not match manifest.csv.")
    if sha256(replica_source_bytes) != replica_row["source_sha256"]:
        raise ValueError("Replica Japanese source SHA-256 does not match manifest.csv.")
    if master_row["source_sha256"] != replica_row["source_sha256"]:
        raise ValueError("The manifest does not confirm identical source SHA-256 values.")
    if git_blob_sha(master_source_bytes) != pair["github_git_blob_sha"]:
        raise ValueError("Master Git blob SHA does not match manual_source_equivalence.csv.")
    if git_blob_sha(replica_source_bytes) != pair["github_git_blob_sha"]:
        raise ValueError("Replica Git blob SHA does not match manual_source_equivalence.csv.")
    if master_source_bytes != replica_source_bytes:
        raise ValueError("The Japanese source files are not byte-identical.")

    source_size = png_size(master_source_bytes, str(master_source_path))
    expected_size = f"{source_size[0]}x{source_size[1]}"
    if pair.get("master_dimensions") != expected_size or pair.get("replica_dimensions") != expected_size:
        raise ValueError("Source dimensions do not match the registered duplicate-pair record.")

    folder = safe_folder(character)
    master_path = (
        workbench / "manual_masters" / "Crunchyroll" / folder
        / f"chara_name_{args.master_id}.png"
    )
    if not master_path.is_file():
        raise FileNotFoundError(
            f"Place the translated master PNG here first: {master_path.relative_to(repo)}"
        )
    master_bytes = master_path.read_bytes()
    master_size = png_size(master_bytes, str(master_path))
    if master_size != source_size:
        raise ValueError(
            f"Translated master canvas {master_size} must exactly match its Japanese source "
            f"canvas {source_size}; resizing/padding is not allowed for this byte-identical pair."
        )

    stage_path = (
        workbench / "05_MANUAL_REPLICAS" / "Crunchyroll" / folder
        / f"chara_name_{args.replica_id}.png"
    )
    game_path = repo / GAME_PREFIX / folder / f"chara_name_{args.replica_id}.png"

    destinations = [stage_path]
    if args.integrate:
        destinations.append(game_path)
    for destination in destinations:
        if destination.exists() and destination.read_bytes() != master_bytes:
            raise FileExistsError(
                f"Refusing to overwrite a different existing file: {destination.relative_to(repo)}"
            )

    output = {
        "character": character,
        "master_id": args.master_id,
        "replica_id": args.replica_id,
        "target_style": master_row["target_style"],
        "dimensions": expected_size,
        "source_equivalence": "BYTE_IDENTICAL",
        "status": "DRY_RUN_VALIDATED" if args.dry_run else ("INTEGRATED" if args.integrate else "STAGED_ONLY"),
        "stage_path": str(stage_path.relative_to(repo)),
        "game_path": str(game_path.relative_to(repo)) if args.integrate else None,
    }

    if args.dry_run:
        print(json.dumps(output, indent=2))
        return 0

    atomic_write(stage_path, master_bytes)
    if args.integrate:
        atomic_write(game_path, master_bytes)

    log_path = workbench / "manual_replication_log.csv"
    existing = read_csv(log_path) if log_path.is_file() else []
    existing = [
        row for row in existing
        if not (
            row.get("character_name") == character
            and row.get("master_texture_id") == str(args.master_id)
            and row.get("replica_texture_id") == str(args.replica_id)
        )
    ]
    existing.append({
        "character_name": character,
        "master_texture_id": str(args.master_id),
        "replica_texture_id": str(args.replica_id),
        "target_dimensions": expected_size,
        "padding_offset": "0,0",
        "workbench_output": str(stage_path.relative_to(repo)),
        "game_output": str(game_path.relative_to(repo)) if args.integrate else "",
        "verification": (
            "PASS_BYTE_IDENTICAL_SOURCE_AND_MASTER_PIXELS_INTEGRATED"
            if args.integrate else "PASS_BYTE_IDENTICAL_SOURCE_AND_MASTER_PIXELS_STAGED"
        ),
    })
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=LOG_FIELDS)
    writer.writeheader()
    writer.writerows(existing)
    atomic_write(log_path, stream.getvalue().encode("utf-8-sig"))

    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
