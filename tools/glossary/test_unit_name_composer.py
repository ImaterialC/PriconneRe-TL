#!/usr/bin/env python3
"""Unit tests for deterministic tools/glossary/unit_name_composer.py."""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from unit_name_composer import UnitNameComposer

DB_PATH = Path(r"D:\Kyouka-Asset-Explorer-Beta\master_cdb_derived.db")


class UnitNameComposerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.composer = UnitNameComposer.from_file()

    def test_standard_and_variant_composition(self) -> None:
        self.assertEqual(self.composer.compose("キャル"), "Kyaru")
        self.assertEqual(self.composer.compose("ペコリーヌ（サマー）"), "Pecorine (Summer)")
        self.assertEqual(self.composer.compose("ネフィ＝ネラ（鬼面仏心）"), "Nephi Nela (Kimenbushin)")
        self.assertEqual(self.composer.compose("ミソギ＆ミミ＆キョウカ"), "Misogi&Mimi&Kyouka")

    def test_variant_ampersand_normalization(self) -> None:
        composer = UnitNameComposer(
            {
                "schema_version": 3,
                "entries": [
                    {"category": "character", "jp": "試験花子", "en": "Test Hanako"},
                    {"category": "variant", "jp": "春＆夏", "en": "Spring & Summer"},
                ],
            }
        )
        for variant in ("春＆夏", "春&夏", "春 & 夏", " 春  ＆  夏 "):
            with self.subTest(variant=variant):
                self.assertEqual(
                    composer.compose(f"試験花子（{variant}）"),
                    "Test Hanako (Spring & Summer)",
                )

    def test_character_duo_trio_ampersand_normalization(self) -> None:
        for jp in ("アキノ&サレン", "アキノ＆サレン", "アキノ & サレン"):
            with self.subTest(jp=jp):
                self.assertEqual(self.composer.compose(jp), "Akino&Saren")
                self.assertEqual(self.composer.compose(f"{jp}（サマー）"), "Akino&Saren (Summer)")
        for jp in ("ミソギ&ミミ&キョウカ", "ミソギ＆ミミ＆キョウカ", "ミソギ & ミミ ＆ キョウカ"):
            with self.subTest(jp=jp):
                self.assertEqual(self.composer.compose(jp), "Misogi&Mimi&Kyouka")

    def test_collab_unit_overrides(self) -> None:
        self.assertEqual(self.composer.compose("リン（デレマス）", unit_id=112501), "Rin (Deremas)")
        self.assertEqual(self.composer.compose("マホ（ガルパン）", unit_id=139301), "Maho (GuP)")
        self.assertEqual(self.composer.compose("リン", unit_id=102601), "Rin")
        self.assertEqual(self.composer.compose("マホ", unit_id=101001), "Maho")

    def test_non_playable_units_resolution_and_override_precedence(self) -> None:
        self.assertEqual(self.composer.compose("晶", unit_id=906802), "Akira")
        self.assertEqual(self.composer.compose("主人公", unit_id=191501), "Protagonist")
        self.assertEqual(self.composer.compose("主人公", unit_id=900001), "Protagonist")
        self.assertEqual(self.composer.compose("ドクロ親父（サマー）", unit_id=427101), "Skull Father (Summer)")

        # unit_overrides takes precedence over non_playable_units when both share a unit_id
        composer = UnitNameComposer(
            {
                "schema_version": 3,
                "entries": [],
                "unit_overrides": {"906802": {"display_en": "Akira (Override)"}},
                "non_playable_units": {"906802": {"display_en": "Akira"}},
            }
        )
        self.assertEqual(composer.compose("晶", unit_id=906802), "Akira (Override)")

    def test_all_db_unit_profile_names_compose_cleanly(self) -> None:
        if not DB_PATH.exists():
            self.skipTest("master_cdb_derived.db not present")
        conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT unit_id, unit_name FROM unit_profile").fetchall()
        finally:
            conn.close()
        self.assertGreater(len(rows), 300)
        for uid, uname in rows:
            composed = self.composer.compose(uname, unit_id=int(uid))
            self.assertTrue(composed.strip(), f"Empty composition for {uid}:{uname}")


if __name__ == "__main__":
    unittest.main()
