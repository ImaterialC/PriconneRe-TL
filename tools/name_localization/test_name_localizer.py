#!/usr/bin/env python3
"""Offline unit tests for tools/name_localization/ Round 5 pipeline."""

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
        # Akari: 2* Pink existing, 3* Angel needs recolor (256x128), 3* Xmas recolor + pad (512x128)
        (100601, 2, "Akari", "AkariJP", 100601, "浅倉杏美"),
        (115201, 3, "Akari (Angel)", "AkariAngelJP", 100601, "浅倉杏美"),
        (124001, 3, "Akari (Christmas)", "AkariXmasJP", 100601, "浅倉杏美"),
        # Generic homonym with unknown suffix and different VA (must isolate to [Colab] and reject Akari template)
        (139501, 3, "Akari (OtherWorld)", "AkariOtherJP", 139501, "早見沙織"),
        # Maho vs Maho (Garupan) collab homonym isolation + homonym-only (GuP) tagging test
        (101001, 3, "Maho", "マホ", 101001, "内田真礼"),
        (139201, 2, "Miho (Garupan)", "ミホ（ガルパン）", 139201, "渕上舞"),
        (139301, 3, "Maho (Garupan)", "マホ（ガルパン）", 139301, "田中理恵"),
        (139401, 3, "Erika (Garupan)", "エリカ（ガルパン）", 139401, "生天目仁美"),
        # Rin vs Rin (IM@S CG) collab isolation test
        (101101, 2, "Rin", "RinJP", 101101, "小岩井ことり"),
        (114001, 2, "Rin (Ranger)", "RinRangerJP", 101101, "小岩井ことり"),
        (112501, 3, "Rin (IM@S CG)", "RinImasJP", 112501, "福原綾香"),
        (129901, 3, "Uzuki (IM@S CG)", "UzukiImasJP", 129901, "大橋彩香"),
        # Duo detection follows explicit names, not Princess Form ID ranges.
        (180101, 3, "Hiyori", "ヒヨリ", 180101, "東山奈央"),
        (180201, 3, "Yui", "ユイ", 180201, "種田梨沙"),
        (180301, 3, "Rei", "レイ", 180301, "早見沙織"),
        (180401, 3, "Pecorine (Princess)", "ペコリーヌ（プリンセス）", 180401, "M・A・O"),
        (180501, 3, "Kokkoro", "コッコロ", 180501, "伊藤美来"),
        (180601, 3, "Kyaru", "キャル", 180601, "立花理香"),
        (180701, 3, "Anne & Grea", "アン＆グレア", 180701, "日笠陽子、福原綾香"),
        (170101, 3, "Anne and Grea", "アン＆グレア", 170101, "日笠陽子、福原綾香"),
        (181201, 3, "Sheffy", "シェフィ", 181201, ""),
        # Locked names are base-name overrides and carry through alt suffixes.
        (136901, 3, "Rurui", "ルルィ", 136901, ""),
        (134701, 3, "Ho-oh", "ホウオウ", 134701, ""),
        (180801, 3, "Misogi & Mimi & Kyoka", "ミソギ＆ミミ＆キョウカ", 180801, ""),
        (126001, 3, "Qulia", "クリア", 126001, ""),
        (135301, 3, "Qulia (Summer)", "クリア（サマー）", 126001, ""),
        (132301, 3, "Louise-Marie", "ルイズマリー", 132301, ""),
        (139901, 3, "Louise-Marie (Summer)", "ルイズマリー（サマー）", 132301, ""),
        (145001, 3, "Kyoka (Summer)", "キョウカ（サマー）", 145001, ""),
        # JP-only missing character with 2 alts (master-once grouping test + FALLBACK_VA_MAP test)
        (140101, 3, "Lyrael", "LyraelJP", 140101, "河瀬茉希"),
        (140201, 3, "Lyrael (Summer)", "LyraelSummerJP", 140101, "河瀬茉希"),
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
                    "伊藤美来=Miku Ito",
                    "市ノ瀬加那=Kana Ichinose",
                    "大橋彩香=Ayaka Ohashi",
                    "洲崎綾=Aya Suzaki",
                    "大西沙織=Saori Onishi",
                    "田中理恵=Rie Tanaka",
                    "内田真礼=Maaya Uchida",
                    "早見沙織=Saori Hayami",
                ]
            ),
            encoding="utf-8",
        )

        pink_rgba = (240, 90, 150, 255)
        gold_rgba = (245, 195, 45, 255)

        if nl.PIL_AVAILABLE:
            write_multitone_nameplate_png(
                self.en_root / "Crunchyroll/Pecorine/chara_name_1058.png",
                256,
                128,
                highlight_rgb=(255, 244, 249),
                midtone_rgb=(245, 118, 174),
                stroke_rgb=(150, 32, 86),
            )
            write_multitone_nameplate_png(
                self.en_root / "Crunchyroll/Pecorine/chara_name_1075.png",
                256,
                128,
                highlight_rgb=(255, 252, 240),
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
        write_solid_rgba_png(self.en_root / "Crunchyroll/Maho/chara_name_1010.png", 256, 128, gold_rgba)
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
            (1395, 256, 128, gold_rgba),  # Akari (OtherWorld): unknown suffix, different VA -> [Colab] MISSING_MASTER
            (1010, 256, 128, gold_rgba),  # Maho existing (Maaya Uchida)
            (1393, 512, 128, gold_rgba),  # Maho (Garupan) (Rie Tanaka) -> [Colab] MISSING_MASTER
            (1140, 256, 128, pink_rgba),  # Rin (Ranger) exact match Rin Pink
            (1125, 256, 128, gold_rgba),  # Rin (IM@S CG) existing in [Colab]
            (1299, 256, 128, gold_rgba),  # Uzuki (IM@S CG) missing master in [Colab]
            (1801, 512, 128, gold_rgba),  # Solo Hiyori Princess Form
            (1804, 512, 128, gold_rgba),  # Solo Pecorine Princess Form
            (1807, 512, 128, gold_rgba),  # Genuine name-marked duo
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
        self.assertEqual(by_id[1010].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1125].bucket, nl.BUCKET_EXISTING)
        self.assertEqual(by_id[1100].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertFalse(by_id[1100].padded)
        self.assertEqual(by_id[1111].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertTrue(by_id[1111].padded)
        self.assertEqual(by_id[1111].padding_offset, "128,0")
        self.assertEqual(by_id[1205].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1205].folder_name, "Chieru")
        self.assertEqual(by_id[1140].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1140].folder_name, "Rin")
        self.assertEqual(by_id[1152].bucket, nl.BUCKET_NEEDS_RECOLOR)
        self.assertEqual(by_id[1240].bucket, nl.BUCKET_NEEDS_RECOLOR)
        self.assertTrue(by_id[1240].padded)
        self.assertEqual(by_id[1299].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1299].folder_name, "[Colab]")
        self.assertEqual(by_id[1801].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1801].folder_name, "Hiyori")
        self.assertEqual(by_id[1804].bucket, nl.BUCKET_EXACT_MATCH)
        self.assertEqual(by_id[1804].folder_name, "Pecorine")
        self.assertEqual(by_id[1807].folder_name, "[Duo]")
        self.assertEqual(by_id[1804].voice_en, "M・A・O")
        self.assertEqual(by_id[1401].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1401].voice_en, "Maki Kawase")
        self.assertEqual(by_id[1185].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(by_id[1129].bucket, nl.BUCKET_MISSING_MASTER)
        self.assertTrue(by_id[1129].in_new_folder)
        self.assertEqual(by_id[9999].bucket, nl.BUCKET_SPECIAL_STYLE)

        self.assertFalse((self.en_root / "Generated").exists())
        self.assertFalse(Path(f"{self.db_path}-wal").exists())
        self.assertFalse(Path(f"{self.db_path}-shm").exists())

        missing_lyrael = self.work_dir / "reports/Missing_Masters/Lyrael/chara_name_1401.png"
        self.assertTrue(missing_lyrael.is_file())
        self.assertEqual(nl.sha256_file(missing_lyrael), nl.sha256_file(self.jp_dir / "chara_name_1401.png"))

        for report_path in reports.values():
            self.assertTrue(report_path.is_file())
        with reports["missing_masters"].open("r", encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        lyrael_rows = [r for r in rows if r["base_character"] == "Lyrael"]
        self.assertEqual(len(lyrael_rows), 1)
        self.assertEqual(lyrael_rows[0]["alt_count"], "2")

    def test_maho_garupan_isolates_to_colab_and_normalizes_to_gup(self) -> None:
        db_records, _ = nl.load_master_db(self.db_path, set(), {"maho": "Maho"})
        maho_base = db_records[1010]
        miho_gup = db_records[1392]
        maho_gup = db_records[1393]
        erika_gup = db_records[1394]

        self.assertFalse(maho_base.is_collab)
        self.assertEqual(maho_base.folder_name, "Maho")

        # All three Garupan units stay routed to [Colab]
        for rec in (miho_gup, maho_gup, erika_gup):
            self.assertTrue(rec.is_collab)
            self.assertEqual(rec.folder_name, "[Colab]")

        # Homonym collision (1393 Maho vs 1010 Maho) keeps normalized (GuP) tag
        self.assertNotEqual(maho_base.character_key, maho_gup.character_key)
        self.assertTrue(maho_gup.is_homonym)
        self.assertEqual(maho_gup.base_character, "Maho (Garupan)")
        self.assertEqual(nl.format_draft_display_name(maho_gup), "Maho (GuP)")

        # Non-colliding Garupan units (1392 Miho, 1394 Erika) strip (Garupan)/(GuP) on Line 1
        self.assertFalse(miho_gup.is_homonym)
        self.assertFalse(erika_gup.is_homonym)
        self.assertEqual(nl.format_draft_display_name(miho_gup), "Miho")
        self.assertEqual(nl.format_draft_display_name(erika_gup), "Erika")

        # Already-shortened (GuP) tag on a non-homonym unit is also stripped
        gup_short_non_homonym = nl.UnitRecord(
            texture_id=1392,
            unit_ids=(139201,),
            original_unit_ids=(139201,),
            unit_name="Miho (GuP)",
            unit_name_jp="ミホ",
            rarity=2,
            target_style=nl.STYLE_PINK,
            base_character="Miho (GuP)",
            character_key="collab::miho (gup)",
            folder_name="[Colab]",
            is_collab=True,
            is_duo=False,
            mapping_status="MAPPED",
            profile_status="PROFILE_MATCHED",
            voice_jp="渕上舞",
            is_homonym=False,
        )
        self.assertEqual(nl.format_draft_display_name(gup_short_non_homonym), "Miho")

        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            recolor=nl.PIL_AVAILABLE,
            allow_remote_va_fetch=False,
        )
        by_id = {d.texture_id: d for d in decisions}
        gup_dec = by_id[1393]
        self.assertEqual(gup_dec.bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(gup_dec.folder_name, "[Colab]")
        self.assertIsNone(gup_dec.source_en_path)
        self.assertEqual(gup_dec.voice_en, "Rie Tanaka")
        if nl.PIL_AVAILABLE:
            self.assertTrue(gup_dec.draft_rendered)
            self.assertEqual(
                gup_dec.output_path,
                self.work_dir / "reports/Draft_Rendered/[Colab]/chara_name_1393.png",
            )
            self.assertTrue(gup_dec.output_path.is_file())

    def test_generic_homonym_unknown_suffix_different_va_rejects_template_match(self) -> None:
        decisions, _ = nl.run_pipeline(
            repo_root=self.root,
            master_db=self.db_path,
            jp_dir=self.jp_dir,
            en_root=self.en_root,
            work_dir=self.work_dir,
            apply_changes=False,
            allow_remote_va_fetch=False,
        )
        by_id = {d.texture_id: d for d in decisions}
        homonym = by_id[1395]
        self.assertEqual(homonym.bucket, nl.BUCKET_MISSING_MASTER)
        self.assertEqual(homonym.folder_name, "[Colab]")
        self.assertEqual(homonym.base_character, "Akari (OtherWorld)")
        self.assertIsNone(homonym.source_en_path)
        self.assertEqual(homonym.voice_en, "Saori Hayami")

        # Validator VA-parity guardrail must fail if a manifest pairs conflicting non-empty voice_jp values.
        bad_rows = [
            {
                "filename": "chara_name_1393.png",
                "bucket": "EXACT_MATCH",
                "unit_name": "Maho (Garupan)",
                "source_en_path": "Crunchyroll/Maho/chara_name_1010.png",
                "source_en_voice_jp": "内田真礼",
                "voice_jp": "田中理恵",
            }
        ]
        with self.assertRaises(RuntimeError):
            val.verify_va_parity(bad_rows)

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

    def test_va_translation_mao_protection_and_fallback_map(self) -> None:
        va_map = nl.load_va_translation_map(self.root, allow_remote_fetch=False)
        self.assertEqual(nl.translate_va_name("M・A・O", va_map), "M・A・O")
        self.assertEqual(nl.translate_va_name("Ｍ・Ａ・Ｏ", va_map), "M・A・O")
        self.assertEqual(nl.translate_va_name("M・A・O・伊藤美来", va_map), "M・A・O & Miku Ito")
        self.assertEqual(nl.translate_va_name("市ノ瀬加那", va_map), "Kana Ichinose")
        self.assertEqual(nl.translate_va_name("河瀬茉希", va_map), "Maki Kawase")
        self.assertEqual(nl.translate_va_name("ファイルーズあい", va_map), "Fairouz Ai")
        self.assertEqual(nl.translate_va_name("伊藤美来/市ノ瀬加那", va_map), "Miku Ito & Kana Ichinose")
        self.assertEqual(nl.translate_va_name("伊藤美来、大橋彩香、洲崎綾", va_map), "Miku Ito, Ayaka Ohashi & Aya Suzaki")
        self.assertEqual(
            nl.translate_va_name(
                "日笠陽子、福原綾香",
                {"日笠陽子、福原綾香": "Yōko Hikasa, Ayaka Fukuhara"},
            ),
            "Yōko Hikasa & Ayaka Fukuhara",
        )
        self.assertEqual(nl.FALLBACK_VA_MAP["大久保瑠美"], "Rumi Ōkubo")
        self.assertEqual(nl.FALLBACK_VA_MAP["桑島法子"], "Hōko Kuwashima")
        self.assertEqual(nl.translate_va_name("大久保瑠美", nl.FALLBACK_VA_MAP), "Rumi Ōkubo")
        self.assertEqual(nl.translate_va_name("桑島法子", nl.FALLBACK_VA_MAP), "Hōko Kuwashima")

    def test_duo_detection_and_locked_character_name_overrides(self) -> None:
        records, _ = nl.load_master_db(self.db_path, set(), {})
        for texture_id in (1801, 1802, 1803, 1804, 1805, 1806, 1812):
            self.assertFalse(records[texture_id].is_duo, f"{texture_id} should be a solo Princess Form")
        self.assertTrue(records[1807].is_duo)
        self.assertTrue(records[1701].is_duo)  # JP ＆ marker outside the 18xx range

        self.assertEqual(records[1369].base_character, "Lului")
        self.assertEqual(records[1369].folder_name, "Lului")
        self.assertEqual(records[1347].base_character, "Ho-oh")
        self.assertEqual(records[1808].unit_name, "Misogi & Mimi & Kyouka")
        self.assertEqual(records[1260].base_character, "Quria")
        self.assertEqual(records[1353].base_character, "Quria")
        self.assertEqual(records[1323].base_character, "Louise Marie")
        self.assertEqual(records[1399].base_character, "Louise Marie")
        self.assertEqual(records[1450].base_character, "Kyouka")

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_render_draft_line2_white_outer_glow_and_inline_tag(self) -> None:
        font = nl.resolve_draft_font()
        if font is None:
            self.skipTest("No TrueType font available on this system")
        out_path = self.work_dir / "glow_test/chara_name_1393.png"
        nl.render_draft_png(
            text="Maho (GuP)",
            width=512,
            height=128,
            style=nl.STYLE_GOLDEN,
            font_path=font,
            dst_path=out_path,
            va_text="Rie Tanaka",
        )
        self.assertTrue(out_path.is_file())
        with nl.Image.open(out_path) as img:
            rgba = img.convert("RGBA")
            self.assertEqual(rgba.size, (512, 128))
            # Inspect the lower half (where Line 2 "VA: Rie Tanaka" sits) for soft white outer glow pixels
            glow_pixels = 0
            for y in range(64, 128):
                for x in range(512):
                    r, g, b, a = rgba.getpixel((x, y))
                    if r >= 235 and g >= 235 and b >= 235 and 10 <= a <= 230:
                        glow_pixels += 1
            self.assertGreater(glow_pixels, 20, "Expected soft white outer glow pixels behind Line 2 VA:")

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_draft_font_renders_macrons_without_clipping(self) -> None:
        font_path = nl.resolve_draft_font()
        if font_path is None:
            self.skipTest("No TrueType font available on this system")
        font = nl.ImageFont.truetype(str(font_path), 36)
        for macron, plain in (("Ō", "O"), ("ō", "o"), ("Ū", "U"), ("ū", "u")):
            self.assertNotEqual(tuple(font.getmask(macron)), tuple(font.getmask(plain)))

        out_path = self.work_dir / "macron_test/chara_name_1393.png"
        nl.render_draft_png(
            text="Ōō Ūū",
            width=512,
            height=128,
            style=nl.STYLE_GOLDEN,
            font_path=font_path,
            dst_path=out_path,
            va_text="Rumi Ōkubo & Hōko Kuwashima",
        )
        with nl.Image.open(out_path) as img:
            bounds = img.convert("RGBA").getchannel("A").getbbox()
            self.assertIsNotNone(bounds)
            left, top, right, bottom = bounds
            self.assertGreater(left, 0)
            self.assertGreater(top, 0)
            self.assertLess(right, img.width)
            self.assertLess(bottom, img.height)

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_render_draft_round5_layout_proportions_and_colors(self) -> None:
        font_path = nl.resolve_draft_font()
        if font_path is None:
            self.skipTest("No TrueType font available on this system")

        def measure_solid_bands(png_path: Path) -> tuple[tuple[int, int, int, int], int, int, int, int, int]:
            with nl.Image.open(png_path) as img:
                rgba = img.convert("RGBA")
                w, h = rgba.size
                bounds = rgba.getchannel("A").getbbox()
                assert bounds is not None
                pix = rgba.load()
                row_solid = [sum(1 for x in range(w) if pix[x, y][3] >= 140) for y in range(h)]
                mid = min(range(int(h * 0.50), int(h * 0.78)), key=lambda y: row_solid[y])
                l1_ys = [y for y in range(0, mid + 1) if row_solid[y] > 2]
                l2_ys = [y for y in range(mid, h) if row_solid[y] > 2]
                assert l1_ys and l2_ys
                return bounds, l1_ys[0], l1_ys[-1], l2_ys[0], l2_ys[-1], l2_ys[0] - l1_ys[-1] - 1

        cases = [
            ("miho_1392.png", "Miho", 256, 128, nl.STYLE_PINK, "Mai Fuchigami", 12),
            ("misora_1182.png", "Misora", 256, 128, nl.STYLE_GOLDEN, "Akari Kitō", 12),
            ("nea_1233.png", "Nea", 256, 128, nl.STYLE_GOLDEN, "Azumi Waki", 12),
            ("anemone_1296.png", "Anemone", 256, 128, nl.STYLE_GOLDEN, "Hina Tachibana", 12),
            ("vampy_1223.png", "Vampy", 256, 128, nl.STYLE_GOLDEN, "Rie Kugimiya", 4),
            ("ranpha_1181.png", "Ranpha", 256, 128, nl.STYLE_GOLDEN, "Sayaka Harada", 4),
            ("lyrael_1265.png", "Lyrael", 512, 128, nl.STYLE_GOLDEN, "Maki Kawase", 4),
            ("nephi_1297.png", "Nephi Nela", 512, 128, nl.STYLE_GOLDEN, "Rumi Ōkubo", 4),
            ("maho_1393.png", "Maho (GuP)", 512, 128, nl.STYLE_GOLDEN, "Rie Tanaka", 12),
            ("erika_1394.png", "Erika", 512, 128, nl.STYLE_GOLDEN, "Hitomi Nabatame", 12),
            (
                "trio_1808.png",
                "Misogi & Mimi & Kyouka",
                512,
                128,
                nl.STYLE_GOLDEN,
                "Sumire Morohoshi, Rina Hidaka & Yui Ogura",
                4,
            ),
        ]

        l1_heights: dict[str, int] = {}
        for filename, text, w, h, style, va, min_gap_px in cases:
            out_path = self.work_dir / "round5_test" / filename
            nl.render_draft_png(
                text=text,
                width=w,
                height=h,
                style=style,
                font_path=font_path,
                dst_path=out_path,
                va_text=va,
            )
            bounds, l1_t, l1_b, l2_t, l2_b, gap_px = measure_solid_bands(out_path)
            left, top, right, bottom = bounds
            self.assertGreater(left, 0, f"{filename} clipped left edge: {bounds}")
            self.assertGreater(top, 0, f"{filename} clipped top edge: {bounds}")
            self.assertLess(right, w, f"{filename} clipped right edge: {bounds}")
            self.assertLess(bottom, h, f"{filename} clipped bottom edge: {bounds}")
            self.assertGreaterEqual(
                gap_px,
                min_gap_px,
                f"{filename} inter-line solid gap too tight ({gap_px}px < {min_gap_px}px)",
            )
            l1_heights[filename] = l1_b - l1_t + 1
            # Verify dominant Line 1 hierarchy over Line 2 white fill
            with nl.Image.open(out_path) as img:
                rgba = img.convert("RGBA")
                pix = rgba.load()
                l2_white_ys = [
                    y
                    for y in range(l2_t, l2_b + 1)
                    if any(
                        pix[x, y][0] >= 240 and pix[x, y][1] >= 240 and pix[x, y][2] >= 240 and pix[x, y][3] >= 220
                        for x in range(w)
                    )
                ]
                self.assertTrue(l2_white_ys, f"{filename} missing crisp white VA fill")
                l2_fill_h = l2_white_ys[-1] - l2_white_ys[0] + 1
                self.assertLessEqual(
                    l2_fill_h / (l1_b - l1_t + 1),
                    0.46,
                    f"{filename} VA line too tall relative to Line 1 ({l2_fill_h} / {l1_b - l1_t + 1})",
                )
                # Verify wide luminous white outer halo behind Line 2
                halo_px = sum(
                    1
                    for y in range(64, h)
                    for x in range(w)
                    if pix[x, y][0] >= 230 and pix[x, y][1] >= 230 and pix[x, y][2] >= 230 and 15 <= pix[x, y][3] <= 210
                )
                self.assertGreater(halo_px, 200, f"{filename} missing wide white outer halo behind VA:")

        # Squeeze-first fitting: Anemone (256w) retains commanding Line 1 height even on wide bold fonts
        self.assertGreaterEqual(
            l1_heights["anemone_1296.png"],
            50,
            f"Expected Anemone to preserve commanding Line 1 height via squeeze-first: {l1_heights}",
        )

        # Verify empirically calibrated Crunchyroll PINK & GOLDEN palette stops
        self.assertGreaterEqual(nl.DRAFT_PINK_STROKE_L1_STOPS[-1][0], 1.0)
        self.assertGreaterEqual(nl.DRAFT_PINK_STROKE_L1_STOPS[-1][1][0], 195)
        self.assertGreaterEqual(nl.DRAFT_PINK_STROKE_L1_STOPS[-1][1][1], 90)
        self.assertGreaterEqual(nl.DRAFT_GOLDEN_FILL_STOPS[2][1][2], 135)

        # Single-line (no VA) path also renders cleanly without clipping
        single_path = self.work_dir / "round5_test/single_line.png"
        nl.render_draft_png(
            text="Miho",
            width=256,
            height=128,
            style=nl.STYLE_PINK,
            font_path=font_path,
            dst_path=single_path,
            va_text="",
        )
        with nl.Image.open(single_path) as img:
            bounds = img.convert("RGBA").getchannel("A").getbbox()
            self.assertIsNotNone(bounds)
            self.assertGreater(bounds[0], 0)
            self.assertGreater(bounds[1], 0)
            self.assertLess(bounds[2], 256)
            self.assertLess(bounds[3], 128)

    @unittest.skipUnless(nl.PIL_AVAILABLE, "Pillow is not installed")
    def test_idempotent_regeneration_and_validation(self) -> None:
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

        by_id_2 = {d.texture_id: d for d in decisions_2}
        self.assertFalse(by_id_2[1185].draft_rendered)
        self.assertIsNone(by_id_2[1185].output_path)
        self.assertFalse((self.work_dir / "reports/Draft_Rendered/Karin/chara_name_1185.png").exists())

        self.assertTrue(by_id_2[1401].draft_rendered)
        assert by_id_2[1401].output_path is not None
        self.assertTrue(by_id_2[1401].output_path.is_file())
        self.assertEqual(nl.read_png_dimensions(by_id_2[1401].output_path), (256, 128))
        self.assertEqual(by_id_2[1401].voice_en, "Maki Kawase")

        manifest_rows = val.read_manifest(reports_2["manifest"])
        val.verify_unique_active_filenames(self.en_root)
        va_checked = val.verify_va_parity(manifest_rows)
        gen_count, padded_gen_count = val.verify_generated(self.root, self.en_root, self.jp_dir, manifest_rows)
        rec_count, padded_rec_count = val.verify_recolors(self.root, self.work_dir, self.jp_dir, manifest_rows)
        miss_count = val.verify_missing_masters(self.root, self.work_dir, self.jp_dir, manifest_rows)
        draft_count = val.verify_draft_rendered(self.root, self.work_dir, self.jp_dir, manifest_rows)

        self.assertEqual(va_checked, 7)  # 5 EXACT_MATCH + 2 NEEDS_RECOLOR
        self.assertEqual(gen_count, 5)
        self.assertEqual(padded_gen_count, 2)
        self.assertEqual(rec_count, 2)
        self.assertEqual(padded_rec_count, 1)
        self.assertEqual(miss_count, 9)  # 1395, 1393, 1299, 1801, 1807, 1401, 1402, 1185, 1129
        self.assertEqual(draft_count, 8)  # 9 missing masters minus Karin (1185)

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
            hr, hg, hb, ha = rgba.getpixel((100, 35))
            self.assertEqual(ha, 255)
            self.assertGreaterEqual(hg, hb)
            mr, mg, mb, ma = rgba.getpixel((100, 60))
            self.assertEqual(ma, 255)
            mh, ms, _ = colorsys.rgb_to_hsv(mr / 255.0, mg / 255.0, mb / 255.0)
            self.assertTrue(20.0 <= mh * 360.0 <= 68.0)
            self.assertGreater(ms, 0.4)
            sr, sg, sb, sa = rgba.getpixel((100, 82))
            self.assertEqual(sa, 255)
            sh, _, _ = colorsys.rgb_to_hsv(sr / 255.0, sg / 255.0, sb / 255.0)
            self.assertTrue(15.0 <= sh * 360.0 <= 65.0)
            self.assertEqual(rgba.getpixel((100, 95)), (72, 72, 72, 200))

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
