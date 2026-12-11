#!/usr/bin/env python3
"""Offline unit tests for tools/name_localization/name_localizer.py."""

from __future__ import annotations

import csv
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import name_localizer as nl


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_solid_rgba_png(path: Path, width: int, height: int, rgba: tuple[int, int, int, int]) -> None:
    """Write a valid RGBA PNG using only the Python standard library."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    row = b"\x00" + bytes(rgba) * width
    raw = row * height
    idat = zlib.compress(raw, level=6)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(payload)


def create_fixture_db(db_path: Path) -> None:
    """Create a realistic synthetic master.db with unit_data and unit_profile."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE unit_data (
            unit_id INTEGER PRIMARY KEY,
            rarity INTEGER,
            unit_name TEXT,
            unit_name_jp TEXT,
            original_unit_id INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE unit_profile (
            unit_id INTEGER PRIMARY KEY,
            unit_name TEXT,
            unit_name_jp TEXT
        )
        """
    )
    unit_rows = [
        # Pecorine: 1* Pink existing, 3* Gold existing, 3* Summer alt exact match, 3* Princess 512x128 mismatch
        (105801, 1, "Pecorine", "PecorineJP", 105801),
        (107501, 3, "Pecorine (Summer)", "PecorineSummerJP", 105801),
        (110001, 3, "Pecorine (New Year)", "PecorineNYJP", 105801),
        (111101, 3, "Pecorine (Princess)", "PecorinePrincessJP", 105801),
        # Chieru (lowercase folder drift test): 3* Gold existing, 3* Festival exact match
        (109501, 3, "Chieru", "ChieruJP", 109501),
        (120501, 3, "Chieru (Festival)", "ChieruFestJP", 109501),
        # Akari: 2* Pink existing, 3* Angel needs recolor
        (100601, 2, "Akari", "AkariJP", 100601),
        (115201, 3, "Akari (Angel)", "AkariAngelJP", 100601),
        # Rin vs Rin (IM@S CG) collab isolation test
        (101101, 2, "Rin", "RinJP", 101101),
        (114001, 2, "Rin (Ranger)", "RinRangerJP", 101101),
        (112501, 3, "Rin (IM@S CG)", "RinImasJP", 112501),
        (129901, 3, "Uzuki (IM@S CG)", "UzukiImasJP", 129901),
        # Duo 18xx isolation test
        (180101, 3, "Pecorine & Kokkoro", "PecoKokkoroJP", 180101),
        # JP-only missing character with 2 alts (master-once grouping test)
        (140101, 3, "Lyrael", "LyraelJP", 140101),
        (140201, 3, "Lyrael (Summer)", "LyraelSummerJP", 140101),
        # New folder exclusion test
        (112901, 3, "Homare", "HomareJP", 112901),
        # Loose root custom file test
        (140901, 3, "Eris", "ErisJP", 140901),
    ]
    conn.executemany("INSERT INTO unit_data VALUES (?, ?, ?, ?, ?)", unit_rows)
    conn.executemany(
        "INSERT INTO unit_profile VALUES (?, ?, ?)",
        [(r[0], r[2], r[3]) for r in unit_rows],
    )
    conn.commit()
    conn.close()


class TestNameLocalizer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "master.db"
        self.jp_dir = self.root / "jp_datamine"
        self.en_root = self.root / "src/BepInEx/Translation/en/Other/Alpha/Name"
        self.work_dir = self.root / "_work/name_localization"

        create_fixture_db(self.db_path)

        pink_rgba = (240, 90, 150, 255)
        gold_rgba = (245, 195, 45, 255)

        # Baseline Crunchyroll assets
        write_solid_rgba_png(self.en_root / "Crunchyroll/Pecorine/chara_name_1058.png", 256, 128, pink_rgba)
        write_solid_rgba_png(self.en_root / "Crunchyroll/Pecorine/chara_name_1075.png", 256, 128, gold_rgba)
        write_solid_rgba_png(self.en_root / "Crunchyroll/chieru/chara_name_1095.png", 256, 128, gold_rgba)
        write_solid_rgba_png(self.en_root / "Crunchyroll/Akari/chara_name_1006.png", 256, 128, pink_rgba)
        write_solid_rgba_png(self.en_root / "Crunchyroll/Rin/chara_name_1011.png", 256, 128, pink_rgba)
        write_solid_rgba_png(self.en_root / "Crunchyroll/[Colab]/chara_name_1125.png", 256, 128, gold_rgba)

        # Excluded New folder asset
        write_solid_rgba_png(self.en_root / "New folder/chara_name_1129.png", 256, 128, gold_rgba)

        # Loose root asset
        write_solid_rgba_png(self.en_root / "chara_name_1409.png", 256, 128, gold_rgba)

        # JP datamine assets
        jp_specs = [
            (1058, 256, 128, pink_rgba),
            (1075, 256, 128, gold_rgba),
            (1100, 256, 128, gold_rgba),  # exact match Pecorine Gold
            (1111, 512, 128, gold_rgba),  # dimension mismatch (512x128 vs 256x128)
            (1205, 256, 128, gold_rgba),  # exact match Chieru Gold (folder normalized)
            (1152, 256, 128, gold_rgba),  # Akari needs recolor (only Pink exists)
            (1140, 256, 128, pink_rgba),  # Rin (Ranger) exact match Rin Pink
            (1125, 256, 128, gold_rgba),  # Rin (IM@S CG) existing in [Colab]
            (1299, 256, 128, gold_rgba),  # Uzuki (IM@S CG) missing master in [Colab]
            (1801, 512, 128, gold_rgba),  # Duo missing master in [Duo]
            (1401, 256, 128, gold_rgba),  # Lyrael missing master #1
            (1402, 256, 128, gold_rgba),  # Lyrael missing master #2
            (1129, 256, 128, gold_rgba),  # Homare in New folder (excluded by default)
            (9999, 256, 128, gold_rgba),  # Unknown ID not in master.db
        ]
        for tid, w, h, color in jp_specs:
            write_solid_rgba_png(self.jp_dir / f"chara_name_{tid}.png", w, h, color)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_triage_and_safety(self) -> None:
        decisions, reports = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
        )
        by_id = {d.texture_id: d for d in decisions}

        self.assertEqual(by_id[1058].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1125].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1100].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1205].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1205].folder_name, "Chieru")  # lowercase chieru normalized
        self.assertEqual(by_id[1140].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1140].folder_name, "Rin")
        self.assertEqual(by_id[1111].bucket, nl.BUCKET_SPECIAL_STYLE)  # 512x128 mismatch
        self.assertEqual(by_id[1152].bucket, nl.BUCKET_NEEDS_RECOLOR)
        self.assertEqual(by_id[1299].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1299].folder_name, "[Colab]")
        self.assertEqual(by_id[1801].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1801].folder_name, "[Duo]")
        self.assertEqual(by_id[1401].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1402].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1129].bucket, nl.BUCKET_MISSING_MASTER)  # New folder excluded
        self.assertTrue(by_id[1129].in_new_folder)
        self.assertEqual(by_id[9999].bucket, nl.BUCKET_SPECIAL_STYLE)

        # Dry-run must not create Generated/ files or SQLite sidecars
        self.assertFalse((self.en_root / "Generated").exists())
        self.assertFalse(Path(f"{self.db_path}-wal").exists())
        self.assertFalse(Path(f"{self.db_path}-shm").exists())

        # Verify all report artifacts exist and group Lyrael alts together
        for report_path in reports.values():
            self.assertTrue(report_path.is_file())
        with reports["missing_masters"].open("r", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        lyrael_rows = [r for r in rows if r["base_character"] == "Lyrael"]
        self.assertEqual(len(lyrael_rows), 1)
        self.assertEqual(lyrael_rows[0]["alt_count"], "2")

    def test_apply_and_include_new_folder(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=True,
            include_new_folder=True,
        )
        by_id = {d.texture_id: d for d in decisions}
        self.assertEqual(by_id[1129].bucket, nl.BUCKET_EXISTING)

        gen_peco = self.en_root / "Generated/Pecorine/chara_name_1100.png"
        gen_chieru = self.en_root / "Generated/Chieru/chara_name_1205.png"
        self.assertTrue(gen_peco.is_file())
        self.assertTrue(gen_chieru.is_file())
        self.assertEqual(
            nl.sha256_file(gen_peco),
            nl.sha256_file(self.en_root / "Crunchyroll/Pecorine/chara_name_1075.png"),
        )
        # Crunchyroll original untouched
        self.assertTrue((self.en_root / "Crunchyroll/chieru/chara_name_1095.png").is_file())

    def test_promote_and_fan_out(self) -> None:
        staged_dir = self.work_dir / "Draft_Rendered/Lyrael"
        write_solid_rgba_png(staged_dir / "chara_name_1401.png", 256, 128, (245, 195, 45, 255))

        res = nl.promote_staged_assets(
            repo_root=self.root,
            master_db=self.db_path,
            from_dirs=[self.work_dir / "Draft_Rendered"],
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            apply_changes=True,
            fan_out=True,
        )
        self.assertEqual(len(res["promoted"]), 1)
        self.assertEqual(len(res["fanned_out"]), 1)
        self.assertTrue((self.en_root / "Custom/Lyrael/chara_name_1401.png").is_file())
        self.assertTrue((self.en_root / "Generated/Lyrael/chara_name_1402.png").is_file())

    def test_organize_custom_root(self) -> None:
        moves = nl.organize_custom_root(
            repo_root=self.root,
            master_db=self.db_path,
            en_root=self.en_root,
            apply_changes=True,
        )
        self.assertEqual(len(moves), 1)
        self.assertFalse((self.en_root / "chara_name_1409.png").exists())
        self.assertTrue((self.en_root / "Custom/Eris/chara_name_1409.png").is_file())

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_calibrated_recolor_preserves_dimensions_and_alpha(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            recolor=True,
        )
        akari = {d.texture_id: d for d in decisions}[1152]
        self.assertTrue(akari.recolored)
        self.assertIsNotNone(akari.output_path)
        assert akari.output_path is not None
        self.assertTrue(akari.output_path.is_file())
        self.assertEqual(nl.read_png_dimensions(akari.output_path), (256, 128))
        palette, _, _ = nl.classify_png_palette(akari.output_path)
        self.assertEqual(palette, nl.STYLE_GOLDEN)


if __name__ == "__main__":
    unittest.main()
