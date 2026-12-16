#!/usr/bin/env python3
"""Unit tests for tools/glossary/validate_glossary.py and glossary.json v3 invariants."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from validate_glossary import (
    DEFAULT_GLOSSARY,
    DEFAULT_SCHEMA,
    validate_glossary_data,
)

DB_PATH = Path(r"D:\Kyouka-Asset-Explorer-Beta\master_cdb_derived.db")


class ValidateGlossaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.glossary = json.loads(DEFAULT_GLOSSARY.read_text(encoding="utf-8"))
        cls.schema = json.loads(DEFAULT_SCHEMA.read_text(encoding="utf-8"))

    def test_live_glossary_passes_validation(self) -> None:
        errors, _ = validate_glossary_data(
            self.glossary,
            schema=self.schema,
            db_path=DB_PATH if DB_PATH.exists() else None,
        )
        self.assertEqual(errors, [])

    def test_pr91_and_v3_locks_present(self) -> None:
        entries = self.glossary["entries"]
        by_jp = {e["jp"]: e for e in entries}

        # Verified male locks
        for jp in ("カイザーインサイト", "ユキ", "ユウキ"):
            self.assertEqual(by_jp[jp]["gender"], "M")
            self.assertEqual(by_jp[jp]["pronoun"], "he")
            self.assertEqual(by_jp[jp]["gender_status"], "verified")

        # Real-world aliases linked via entity_id without duplicating identity fields
        self.assertEqual(by_jp["千里真那"]["entity_id"], by_jp["カイザーインサイト"]["id"])
        self.assertEqual(by_jp["虹村雪"]["entity_id"], by_jp["ユキ"]["id"])
        self.assertEqual(by_jp["雪"]["entity_id"], by_jp["ユキ"]["id"])
        self.assertEqual(by_jp["雪"]["mode"], "context_gated")

        # Stage 1 honorific locks (10 slots, :kyun pruned, safe lexeme excludes)
        slots = [s["slot"] for s in self.glossary["honorifics"]["suffixes"]]
        self.assertEqual(
            slots,
            ["san", "kun", "chan", "sama", "senpai", "sensei", "dono", "han", "tan", "cchi"],
        )
        self.assertNotIn("kyun", slots)
        self.assertEqual(
            self.glossary["honorifics"]["suffix_lexeme_excludes"],
            ["さんざん", "ちゃんこ鍋", "ちゃんぽん", "さまよう", "さまよっ", "くんくん"],
        )

        # PR #91 compounds & voice parity (Nephi Nela + Maho exclude_unit_ids)
        for comp in ("ペコさん", "ペコちゃん", "騎士殿さん", "リザ公", "グレ公", "馬ボーン", "ポポじいさん"):
            self.assertIn(comp, by_jp)
        voices_by_id = {v["voice_id"]: v for v in self.glossary["character_voices"]}
        self.assertIn("nephi_nela", voices_by_id)
        self.assertIn("kaiser_insight", voices_by_id)
        self.assertEqual(voices_by_id["maho"].get("exclude_unit_ids"), [139301])

        # Stage 1 loanword & wrap jp_exclude locks
        self.assertIn("サテュレイト・レイ", by_jp["レイ"]["jp_exclude"])
        self.assertIn("アン・ドゥ・トロワ", by_jp["アン"]["jp_exclude"])
        self.assertIn("トモダチ", by_jp["トモ"]["jp_exclude"])
        self.assertIn("ユニオンバースト", by_jp["ユニ"]["jp_exclude"])

    def test_rejects_alias_with_identity_field(self) -> None:
        bad = copy.deepcopy(self.glossary)
        alias = next(e for e in bad["entries"] if "entity_id" in e)
        alias["gender"] = "F"
        errors, _ = validate_glossary_data(bad, schema=self.schema)
        self.assertTrue(any("identity fields" in e or "not" in e for e in errors))

    def test_rejects_unverified_gender_in_auto_mode(self) -> None:
        bad = copy.deepcopy(self.glossary)
        kyaru = next(e for e in bad["entries"] if e["jp"] == "キャル")
        kyaru["gender_status"] = "unverified"
        errors, _ = validate_glossary_data(bad, schema=self.schema)
        self.assertTrue(any("mode='auto' forbidden" in e for e in errors))

    def test_rejects_duplicate_active_auto_jp_context(self) -> None:
        bad = copy.deepcopy(self.glossary)
        bad["entries"].append(
            {
                "id": 1999,
                "category": "character",
                "jp": "キャル",
                "en": "Kyaru Dup",
                "gender": "F",
                "pronoun": "she",
                "gender_status": "verified",
                "mode": "auto",
            }
        )
        errors, _ = validate_glossary_data(bad, schema=self.schema)
        self.assertTrue(any("Duplicate active mode='auto'" in e for e in errors))

    def test_blocks_deprecating_referenced_canonical_entry(self) -> None:
        bad = copy.deepcopy(self.glossary)
        kuuka = next(e for e in bad["entries"] if e["jp"] == "クウカ")
        kuuka["status"] = "deprecated"
        errors, _ = validate_glossary_data(bad, schema=self.schema)
        self.assertTrue(any("Cannot deprecate canonical entry" in e for e in errors))

    def test_rejects_forbidden_repo_glob_key(self) -> None:
        bad = copy.deepcopy(self.glossary)
        bad["meta"]["files_glob"] = "src/**/*.txt"
        errors, _ = validate_glossary_data(bad, schema=self.schema)
        self.assertTrue(any("forbidden repo-specific key" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
