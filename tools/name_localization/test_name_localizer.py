#!/usr/bin/env python3
"""Offline unit tests for tools/name_localization/ Round 2 pipeline."""

from __future__ import annotations

import colorsys
import csv
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_previews as bp
import name_localizer as nl
import validate_name_localization as val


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


def write_multitone_nameplate_png(
    path: Path,
    width: int,
    height: int,
    highlight_rgb: tuple[int, int, int],
    midtone_rgb: tuple[int, int, int],
    stroke_rgb: tuple[int, int, int],
    shadow_rgb: tuple[int, int, int] = (72, 72, 72),
) -> None:
    """Write a synthetic multi-band RGBA nameplate (transparent bg, highlight, midtone, stroke, shadow)."""
    assert nl.PIL_AVAILABLE
    img = nl.Image.new("RGBA", (width, height), (0, 0, 0, 0))
    px = img.load()
    # Center glyph block x in [40..216), y in [28..100)
    for y in range(28, 100):
        for x in range(40, 216):
            if y < 44:
                px[x, y] = (*highlight_rgb, 255)
            elif y < 74:
                px[x, y] = (*midtone_rgb, 255)
            elif y < 90:
                px[x, y] = (*stroke_rgb, 255)
            else:
                px[x, y] = (*shadow_rgb, 200)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")


def create_fixture_db(db_path: Path) -> None:
    """Create a realistic synthetic master.db with unit_data and unit_profile (including voice)."""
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
            unit_name_jp TEXT,
            voice TEXT
        )
        """
    )
    unit_rows = [
        # Pecorine: 1* Pink existing, 3* Gold existing, 3* NY exact match, 3* Princess 512x128 padded same-style
        (105801, 1, "Pecorine", "PecorineJP", 105801, "M・A・O"),
        (107501, 3, "Pecorine (Summer)", "PecorineSummerJP", 105801, "M・A・O"),
        (110001, 3, "Pecorine (New Year)", "PecorineNYJP", 105801, "M・A・O"),
        (111101, 3, "Pecorine (Princess)", "PecorinePrincessJP", 105801, "M・A・O"),
        # Chieru (lowercase folder drift test): 3* Gold existing, 3* Festival exact match
        (109501, 3, "Chieru", "ChieruJP", 109501, "佐倉綾音"),
        (120501, 3, "Chieru (Festival)", "ChieruFestJP", 109501, "佐倉綾音"),
        # Akari: 2* Pink existing, 3* Angel needs recolor (256x128), 3* Wide needs recolor + pad (512x128)
        (100601, 2, "Akari", "AkariJP", 100601, "浅倉杏美"),
        (115201, 3, "Akari (Angel)", "AkariAngelJP", 100601, "浅倉杏美"),
        (124001, 3, "Akari (Christmas)", "AkariXmasJP", 100601, "浅倉杏美"),
        # Rin vs Rin (IM@S CG) collab isolation test
        (101101, 2, "Rin", "RinJP", 101101, "小岩井ことり"),
        (114001, 2, "Rin (Ranger)", "RinRangerJP", 101101, "小岩井ことり"),
        (112501, 3, "Rin (IM@S CG)", "RinImasJP", 112501, "福原綾香"),
        (129901, 3, "Uzuki (IM@S CG)", "UzukiImasJP", 129901, "大橋彩香"),
        # Duo 18xx isolation + multi-VA test
        (180101, 3, "Pecorine & Kokkoro", "PecoKokkoroJP", 180101, "M・A・O・伊藤美来"),
        # JP-only missing character with 2 alts (master-once grouping test)
        (140101, 3, "Lyrael", "LyraelJP", 140101, "市ノ瀬加那"),
        (140201, 3, "Lyrael (Summer)", "LyraelSummerJP", 140101, "市ノ瀬加那"),
        # Karin (1185): hard-excluded from draft rendering
        (118501, 3, "Karin", "KarinJP", 118501, "洲崎綾"),
        # New folder exclusion test
        (112901, 3, "Homare", "HomareJP", 112901, "大西沙織"),
        # Loose root custom file test
        (140901, 3, "Eris", "ErisJP", 140901, "桑島法子"),
    ]
    conn.executemany(
        "INSERT INTO unit_data VALUES (?, ?, ?, ?, ?)",
        [r[:5] for r in unit_rows],
    )
    conn.executemany(
        "INSERT INTO unit_profile VALUES (?, ?, ?, ?)",
        [(r[0], r[2], r[3], r[5]) for r in unit_rows],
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

        # Synthetic local 2_Voice Actress.txt so tests stay 100% offline
        va_file = self.root / nl.VA_LOCAL_REL_PATH
        va_file.parent.mkdir(parents=True, exist_ok=True)
        va_file.write_text(
            "\n".join(
                [
                    "M・A・O=M.A.O",
                    "伊藤美来=Miku Ito",
                    "市ノ瀬加那=Kana Ichinose",
                    "大橋彩香=Ayaka Ohashi",
                    "洲崎綾=Aya Suzaki",
                    "大西沙織=Saori Onishi",
                ]
            ),
            encoding="utf-8",
        )

        pink_rgba = (240, 90, 150, 255)
        gold_rgba = (245, 195, 45, 255)

        if nl.PIL_AVAILABLE:
            # Multi-tone aligned Crunchyroll Pink/Gold pair for Pecorine to train the 2D (V, S) LUT
            write_multitone_nameplate_png(
                self.en_root / "Crunchyroll/Pecorine/chara_name_1058.png",
                256,
                128,
                highlight_rgb=(255, 244, 249),  # sat ~ 0.043, val = 1.0 (pale pastel pink)
                midtone_rgb=(245, 118, 174),
                stroke_rgb=(150, 32, 86),
            )
            write_multitone_nameplate_png(
                self.en_root / "Crunchyroll/Pecorine/chara_name_1075.png",
                256,
                128,
                highlight_rgb=(255, 252, 240),  # sat ~ 0.059, val = 1.0 (pale cream gold)
                midtone_rgb=(248, 200, 56),
                stroke_rgb=(146, 92, 16),
            )
            write_multitone_nameplate_png(
                self.en_root / "Crunchyroll/Akari/chara_name_1006.png",
                256,
                128,
                highlight_rgb=(255, 244, 249),
                midtone_rgb=(245, 118, 174),
                stroke_rgb=(150, 32, 86),
            )
        else:
            write_solid_rgba_png(self.en_root / "Crunchyroll/Pecorine/chara_name_1058.png", 256, 128, pink_rgba)
            write_solid_rgba_png(self.en_root / "Crunchyroll/Pecorine/chara_name_1075.png", 256, 128, gold_rgba)
            write_solid_rgba_png(self.en_root / "Crunchyroll/Akari/chara_name_1006.png", 256, 128, pink_rgba)

        write_solid_rgba_png(self.en_root / "Crunchyroll/chieru/chara_name_1095.png", 256, 128, gold_rgba)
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
            (1111, 512, 128, gold_rgba),  # 512x128 -> padded same-style EXACT_MATCH by default
            (1205, 256, 128, gold_rgba),  # exact match Chieru Gold (folder normalized)
            (1152, 256, 128, gold_rgba),  # Akari needs recolor (256x128)
            (1240, 512, 128, gold_rgba),  # Akari needs recolor + pad (512x128)
            (1140, 256, 128, pink_rgba),  # Rin (Ranger) exact match Rin Pink
            (1125, 256, 128, gold_rgba),  # Rin (IM@S CG) existing in [Colab]
            (1299, 256, 128, gold_rgba),  # Uzuki (IM@S CG) missing master in [Colab]
            (1801, 512, 128, gold_rgba),  # Duo missing master in [Duo]
            (1401, 256, 128, gold_rgba),  # Lyrael missing master #1
            (1402, 256, 128, gold_rgba),  # Lyrael missing master #2
            (1185, 256, 128, gold_rgba),  # Karin missing master (excluded from draft render)
            (1129, 256, 128, gold_rgba),  # Homare in New folder (excluded by default)
            (9999, 256, 128, gold_rgba),  # Unknown ID not in master.db
        ]
        for tid, w, h, color in jp_specs:
            write_solid_rgba_png(self.jp_dir / f"chara_name_{tid}.png", w, h, color)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_triage_padding_and_missing_masters(self) -> None:
        decisions, reports = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            allow_remote_va_fetch=False,
        )
        by_id = {d.texture_id: d for d in decisions}

        self.assertEqual(by_id[1058].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1125].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1100].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertFalse(by_id[1100].padded)
        # Default canvas padding resolves 512x128 same-style -> EXACT_MATCH (padded)
        self.assertEqual(by_id[1111].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertTrue(by_id[1111].padded)
        self.assertEqual(by_id[1111].padding_offset, "128,0")
        self.assertEqual(by_id[1205].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1205].folder_name, "Chieru")
        self.assertEqual(by_id[1140].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1140].folder_name, "Rin")
        self.assertEqual(by_id[1152].bucket, nl.BUCKET_NEEDS_RECOLOR)
        self.assertFalse(by_id[1152].padded)
        # Opposite-style 512x128 -> NEEDS_RECOLOR + padded
        self.assertEqual(by_id[1240].bucket, nl.BUCKET_NEEDS_RECOLOR)
        self.assertTrue(by_id[1240].padded)
        self.assertEqual(by_id[1240].padding_offset, "128,0")
        self.assertEqual(by_id[1299].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1299].folder_name, "[Colab]")
        self.assertEqual(by_id[1801].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1801].folder_name, "[Duo]")
        self.assertEqual(by_id[1401].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1402].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1185].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1129].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertTrue(by_id[1129].in_new_folder)
        self.assertEqual(by_id[9999].bucket, nl.BUCKET_SPECIAL_STYLE)

        # Dry-run must not create Generated/ files or SQLite sidecars
        self.assertFalse((self.en_root / "Generated").exists())
        self.assertFalse(Path(f"{self.db_path}-wal").exists())
        self.assertFalse(Path(f"{self.db_path}-shm").exists())

        # Missing_Masters folder copies should exist in Crunchyroll-style character folders
        missing_lyrael = self.work_dir / "reports/Missing_Masters/Lyrael/chara_name_1401.png"
        self.assertTrue(missing_lyrael.is_file())
        self.assertEqual(nl.sha256_file(missing_lyrael), nl.sha256_file(self.jp_dir / "chara_name_1401.png"))

        # Verify all report artifacts exist and group Lyrael alts together
        for report_path in reports.values():
            self.assertTrue(report_path.is_file())
        with reports["missing_masters"].open("r", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        lyrael_rows = [r for r in rows if r["base_character"] == "Lyrael"]
        self.assertEqual(len(lyrael_rows), 1)
        self.assertEqual(lyrael_rows[0]["alt_count"], "2")

    def test_no_pad_canvas_routes_dimension_mismatches_to_special_review(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            pad_canvas=False,
            allow_remote_va_fetch=False,
        )
        by_id = {d.texture_id: d for d in decisions}
        self.assertEqual(by_id[1111].bucket, nl.BUCKET_SPECIAL_STYLE)
        self.assertEqual(by_id[1240].bucket, nl.BUCKET_SPECIAL_STYLE)

    def test_va_translation_single_and_multi_va(self) -> None:
        va_map = nl.load_va_translation_map(self.root, allow_remote_fetch=False)
        self.assertEqual(nl.translate_va_name("市ノ瀬加那", va_map), "Kana Ichinose")
        self.assertEqual(nl.translate_va_name("M・A・O", va_map), "M.A.O")
        self.assertEqual(nl.translate_va_name("伊藤美来/市ノ瀬加那", va_map), "Miku Ito & Kana Ichinose")
        self.assertEqual(nl.translate_va_name("伊藤美来、大橋彩香、洲崎綾", va_map), "Miku Ito, Ayaka Ohashi & Aya Suzaki")

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_idempotent_regeneration_and_validation(self) -> None:
        # Place stale files before first run to ensure cleanup works
        stale_gen = self.en_root / "Generated/Stale/chara_name_9998.png"
        write_solid_rgba_png(stale_gen, 256, 128, (255, 0, 0, 255))
        stale_draft = self.work_dir / "reports/Draft_Rendered/Karin/chara_name_1185.png"
        write_solid_rgba_png(stale_draft, 256, 128, (255, 0, 0, 255))

        decisions_1, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=True,
            recolor=True,
            allow_remote_va_fetch=False,
        )
        # Second run immediately after first: must remain strictly idempotent
        decisions_2, reports_2 = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=True,
            recolor=True,
            allow_remote_va_fetch=False,
        )

        self.assertFalse(stale_gen.exists())
        self.assertFalse(stale_draft.exists())

        buckets_1 = {d.texture_id: d.bucket for d in decisions_1}
        buckets_2 = {d.texture_id: d.bucket for d in decisions_2}
        self.assertEqual(buckets_1, buckets_2)
        self.assertEqual(buckets_2[1100], nl.BUCKET_EXACT_MATCH)
        self.assertEqual(buckets_2[1111], nl.BUCKET_EXACT_MATCH)
        self.assertEqual(buckets_2[1205], nl.BUCKET_EXACT_MATCH)

        # Verify Karin (1185) is NEVER draft-rendered, while other missing masters ARE rendered
        by_id_2 = {d.texture_id: d for d in decisions_2}
        self.assertFalse(by_id_2[1185].draft_rendered)
        self.assertIsNone(by_id_2[1185].output_path)
        self.assertFalse((self.work_dir / "reports/Draft_Rendered/Karin/chara_name_1185.png").exists())

        self.assertTrue(by_id_2[1401].draft_rendered)
        self.assertIsNotNone(by_id_2[1401].output_path)
        assert by_id_2[1401].output_path is not None
        self.assertTrue(by_id_2[1401].output_path.is_file())
        self.assertEqual(nl.read_png_dimensions(by_id_2[1401].output_path), (256, 128))
        self.assertEqual(by_id_2[1401].voice_en, "Kana Ichinose")

        # Run validator checks against the synthetic output
        manifest_rows = val.read_manifest(reports_2["manifest"])
        val.verify_unique_active_filenames(self.en_root)
        gen_count, padded_gen_count = val.verify_generated(self.root, self.en_root, self.jp_dir, manifest_rows)
        rec_count, padded_rec_count = val.verify_recolors(self.root, self.work_dir, self.jp_dir, manifest_rows)
        miss_count = val.verify_missing_masters(self.root, self.work_dir, self.jp_dir, manifest_rows)
        draft_count = val.verify_draft_rendered(self.root, self.work_dir, self.jp_dir, manifest_rows)

        self.assertEqual(gen_count, 4)
        self.assertEqual(padded_gen_count, 1)
        self.assertEqual(rec_count, 2)
        self.assertEqual(padded_rec_count, 1)
        self.assertEqual(miss_count, 6)
        self.assertEqual(draft_count, 5)  # 6 missing masters minus Karin (1185)

        # Verify build_previews cleans stale sheets and writes all Round 2 contact sheets
        previews_dir = self.work_dir / "reports/previews"
        previews_dir.mkdir(parents=True, exist_ok=True)
        stale_sheet = previews_dir / "recolor_review_sheet_999.png"
        write_solid_rgba_png(stale_sheet, 16, 16, (0, 0, 0, 255))

        sheets = bp.build_previews(repo_root=self.root, jp_dir=self.jp_dir)
        self.assertFalse(stale_sheet.exists())
        self.assertTrue((previews_dir / "recolor_review_sheet_001.png").is_file())
        self.assertTrue((previews_dir / "padded_canvas_review_sheet_001.png").is_file())
        self.assertTrue((previews_dir / "draft_rendered_sheet_001.png").is_file())
        self.assertGreaterEqual(len(sheets["padded"]), 1)
        self.assertGreaterEqual(len(sheets["draft"]), 1)

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_2d_lut_recolor_remaps_highlights_midtones_strokes_and_preserves_shadow(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            recolor=True,
            render_drafts=False,
            allow_remote_va_fetch=False,
        )
        by_id = {d.texture_id: d for d in decisions}
        akari = by_id[1152]
        akari_wide = by_id[1240]
        self.assertTrue(akari.recolored)
        self.assertTrue(akari_wide.recolored)
        assert akari.output_path is not None
        assert akari_wide.output_path is not None

        with nl.Image.open(akari.output_path) as out_img:
            rgba = out_img.convert("RGBA")
            # Highlight pixel (x=100, y=35): remapped from pastel pink to warm cream gold
            hr, hg, hb, ha = rgba.getpixel((100, 35))
            self.assertEqual(ha, 255)
            self.assertGreaterEqual(hg, hb)  # no lingering magenta/pink tint on gold highlight
            # Midtone pixel (x=100, y=60): remapped into gold hue band
            mr, mg, mb, ma = rgba.getpixel((100, 60))
            self.assertEqual(ma, 255)
            mh, ms, _ = colorsys.rgb_to_hsv(mr / 255.0, mg / 255.0, mb / 255.0)
            self.assertTrue(20.0 <= mh * 360.0 <= 68.0)
            self.assertGreater(ms, 0.4)
            # Dark stroke pixel (x=100, y=82): remapped into warm brown/gold stroke
            sr, sg, sb, sa = rgba.getpixel((100, 82))
            self.assertEqual(sa, 255)
            sh, _, _ = colorsys.rgb_to_hsv(sr / 255.0, sg / 255.0, sb / 255.0)
            self.assertTrue(15.0 <= sh * 360.0 <= 65.0)
            # Neutral gray drop shadow (x=100, y=95): preserved untouched
            self.assertEqual(rgba.getpixel((100, 95)), (72, 72, 72, 200))

        # Padded recolor output (1240) must be 512x128 with transparent borders
        self.assertEqual(nl.read_png_dimensions(akari_wide.output_path), (512, 128))
        with nl.Image.open(akari_wide.output_path) as wide_img:
            w_rgba = wide_img.convert("RGBA")
            self.assertEqual(w_rgba.getpixel((10, 60))[3], 0)
            self.assertEqual(w_rgba.getpixel((500, 60))[3], 0)
            self.assertEqual(w_rgba.getpixel((128 + 100, 95)), (72, 72, 72, 200))

    def test_apply_and_include_new_folder(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=True,
            pad_canvas=nl.PIL_AVAILABLE,
            include_new_folder=True,
            allow_remote_va_fetch=False,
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
        staged_dir = self.work_dir / "reports/Draft_Rendered/Lyrael"
        write_solid_rgba_png(staged_dir / "chara_name_1401.png", 256, 128, (245, 195, 45, 255))

        res = nl.promote_staged_assets(
            repo_root=self.root,
            master_db=self.db_path,
            from_dirs=[self.work_dir / "reports/Draft_Rendered"],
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


if __name__ == "__main__":
    unittest.main()
