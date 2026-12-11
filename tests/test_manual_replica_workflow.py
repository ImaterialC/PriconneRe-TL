from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tools.name_localization.replicate_manual_variants import main as existing_replica_main
from tools.name_localization.replicate_manual_exact_pair import (
    git_blob_sha,
    main as exact_pair_main,
)


def png_bytes(size=(8, 4), color=(200, 120, 30, 255)):
    image = Image.new("RGBA", size, color)
    stream = io.BytesIO()
    image.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class ExistingReplicaHelperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.workbench = self.repo / "Name_Workbench"
        self.character = "Fubuki"
        self.folder = self.workbench / "03_YOUR_CHORES" / "Crunchyroll" / self.character
        self.jp_bytes = png_bytes()
        (self.folder / "chara_name_1302.png").parent.mkdir(parents=True, exist_ok=True)
        (self.folder / "chara_name_1302.png").write_bytes(self.jp_bytes)
        (self.folder / "chara_name_1401.png").write_bytes(self.jp_bytes)

        write_csv(
            self.workbench / "manual_replica_plan.csv",
            ["character_name", "master_texture_id", "replica_texture_ids", "source_equivalence", "replica_readiness"],
            [{
                "character_name": self.character,
                "master_texture_id": "1302",
                "replica_texture_ids": "1401",
                "source_equivalence": "PIXEL_IDENTICAL",
                "replica_readiness": "SAFE_AFTER_SINGLE_MASTER_TRANSLATION",
            }],
        )
        write_csv(
            self.workbench / "manifest.csv",
            ["unit_id", "character_name", "target_style", "output_path"],
            [
                {"unit_id": "1302", "character_name": self.character, "target_style": "GOLDEN",
                 "output_path": "Name_Workbench/03_YOUR_CHORES/Crunchyroll/Fubuki/chara_name_1302.png"},
                {"unit_id": "1401", "character_name": self.character, "target_style": "GOLDEN",
                 "output_path": "Name_Workbench/03_YOUR_CHORES/Crunchyroll/Fubuki/chara_name_1401.png"},
            ],
        )
        master_path = self.workbench / "manual_masters" / "Crunchyroll" / self.character / "chara_name_1302.png"
        master_path.parent.mkdir(parents=True, exist_ok=True)
        master_path.write_bytes(png_bytes(color=(240, 180, 40, 255)))

    def tearDown(self):
        self.temp.cleanup()

    def run_helper(self, *args):
        output = io.StringIO()
        with patch("sys.argv", ["replicate_manual_variants.py", *args]), contextlib.redirect_stdout(output):
            existing_replica_main()
        return json.loads(output.getvalue())

    def test_safe_character_group_dry_run_does_not_write(self):
        result = self.run_helper("--character", "Fubuki", "--repository-root", str(self.repo), "--dry-run")
        self.assertEqual(result["status"], "DRY_RUN_VALIDATED")
        self.assertFalse((self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Fubuki/chara_name_1401.png").exists())
        self.assertFalse((self.repo / "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Fubuki/chara_name_1401.png").exists())

    def test_safe_character_group_generation_preserves_master_pixels(self):
        result = self.run_helper("--character", "Fubuki", "--repository-root", str(self.repo))
        self.assertEqual(result["status"], "GENERATED")
        stage = self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Fubuki/chara_name_1401.png"
        game = self.repo / "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Fubuki/chara_name_1401.png"
        with Image.open(stage) as staged, Image.open(game) as integrated:
            self.assertEqual(staged.size, (8, 4))
            self.assertEqual(list(staged.convert("RGBA").get_flattened_data()), list(integrated.convert("RGBA").get_flattened_data()))
            master = Image.open(self.workbench / "manual_masters/Crunchyroll/Fubuki/chara_name_1302.png").convert("RGBA")
            self.assertEqual(list(staged.convert("RGBA").get_flattened_data()), list(master.get_flattened_data()))


class ExactDuplicatePairHelperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self.workbench = self.repo / "Name_Workbench"
        self.character = "Ameth"
        self.master_id = "1317"
        self.replica_id = "1408"
        self.master_rel = "Name_Workbench/03_YOUR_CHORES/Crunchyroll/Ameth/chara_name_1317.png"
        self.replica_rel = "Name_Workbench/03_YOUR_CHORES/Crunchyroll/Ameth/chara_name_1408.png"
        self.jp_bytes = png_bytes()
        for rel in (self.master_rel, self.replica_rel):
            path = self.repo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self.jp_bytes)

        manifest_rows = [
            {"unit_id": self.master_id, "character_name": self.character, "rarity": "3", "target_style": "GOLDEN",
             "output_path": self.master_rel, "source_sha256": sha256(self.jp_bytes)},
            {"unit_id": self.replica_id, "character_name": self.character, "rarity": "3", "target_style": "GOLDEN",
             "output_path": self.replica_rel, "source_sha256": sha256(self.jp_bytes)},
        ]
        write_csv(self.workbench / "manifest.csv",
                  ["unit_id", "character_name", "rarity", "target_style", "output_path", "source_sha256"],
                  manifest_rows)
        pair = {
            "character_name": self.character,
            "master_texture_id": self.master_id,
            "replica_texture_id": self.replica_id,
            "target_style": "GOLDEN",
            "rarity": "3",
            "master_dimensions": "8x4",
            "replica_dimensions": "8x4",
            "master_source_path": self.master_rel,
            "replica_source_path": self.replica_rel,
            "github_git_blob_sha": git_blob_sha(self.jp_bytes),
            "source_bytes": str(len(self.jp_bytes)),
            "source_equivalence": "BYTE_IDENTICAL",
            "current_helper_support": "NO",
            "notes": "Test fixture",
        }
        write_csv(self.workbench / "manual_source_equivalence.csv", list(pair.keys()), [pair])
        master = self.workbench / "manual_masters" / "Crunchyroll" / self.character / f"chara_name_{self.master_id}.png"
        master.parent.mkdir(parents=True, exist_ok=True)
        self.master_bytes = png_bytes(color=(245, 185, 35, 255))
        master.write_bytes(self.master_bytes)

    def tearDown(self):
        self.temp.cleanup()

    def run_exact(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exact_pair_main([
                "--master-id", self.master_id,
                "--replica-id", self.replica_id,
                "--repository-root", str(self.repo),
                *args,
            ])
        return json.loads(output.getvalue())


    def test_safe_folder_preserves_letters_and_spaces(self):
        from tools.name_localization.replicate_manual_exact_pair import safe_folder
        self.assertEqual(safe_folder("Ameth"), "Ameth")
        self.assertEqual(safe_folder("Nephi Nela"), "Nephi Nela")

    def test_default_run_stages_only_and_preserves_exact_master_bytes(self):
        result = self.run_exact()
        self.assertEqual(result["status"], "STAGED_ONLY")
        stage = self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Ameth/chara_name_1408.png"
        game = self.repo / "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Ameth/chara_name_1408.png"
        self.assertEqual(stage.read_bytes(), self.master_bytes)
        self.assertFalse(game.exists())
        with (self.workbench / "manual_replication_log.csv").open(newline="", encoding="utf-8-sig") as stream:
            row = next(csv.DictReader(stream))
        self.assertEqual(row["game_output"], "")
        self.assertIn("STAGED", row["verification"])

    def test_integrate_requires_explicit_flag(self):
        result = self.run_exact("--integrate")
        self.assertEqual(result["status"], "INTEGRATED")
        game = self.repo / "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Ameth/chara_name_1408.png"
        self.assertEqual(game.read_bytes(), self.master_bytes)

    def test_dry_run_writes_nothing(self):
        result = self.run_exact("--dry-run", "--integrate")
        self.assertEqual(result["status"], "DRY_RUN_VALIDATED")
        self.assertFalse((self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Ameth/chara_name_1408.png").exists())
        self.assertFalse((self.repo / "src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Ameth/chara_name_1408.png").exists())

    def test_mutated_source_is_rejected_before_writing(self):
        replica = self.repo / self.replica_rel
        replica.write_bytes(png_bytes(color=(1, 2, 3, 255)))
        with self.assertRaises(ValueError):
            self.run_exact()
        self.assertFalse((self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Ameth/chara_name_1408.png").exists())

    def test_wrong_master_dimensions_are_rejected(self):
        master = self.workbench / "manual_masters/Crunchyroll/Ameth/chara_name_1317.png"
        master.write_bytes(png_bytes(size=(4, 4)))
        with self.assertRaises(ValueError):
            self.run_exact()
        self.assertFalse((self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Ameth/chara_name_1408.png").exists())

    def test_conflicting_stage_file_is_not_overwritten(self):
        stage = self.workbench / "05_MANUAL_REPLICAS/Crunchyroll/Ameth/chara_name_1408.png"
        stage.parent.mkdir(parents=True, exist_ok=True)
        stage.write_bytes(png_bytes(color=(0, 0, 0, 255)))
        with self.assertRaises(FileExistsError):
            self.run_exact()
        self.assertNotEqual(stage.read_bytes(), self.master_bytes)


if __name__ == "__main__":
    unittest.main()
