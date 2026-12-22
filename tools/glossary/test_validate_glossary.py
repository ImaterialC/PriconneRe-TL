#!/usr/bin/env python3
"""Unit tests for tools/glossary/validate_glossary.py and glossary.json v3 invariants."""

from __future__ import annotations

import builtins
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from validate_glossary import (
    DEFAULT_GLOSSARY,
    DEFAULT_SCHEMA,
    validate_glossary_data,
    validate_supported_rule_declarations,
    validate_candidate_conflicts,
    validate_display_conflicts,
    main,
)

DB_PATH = Path(r"D:\Kyouka-Asset-Explorer-Beta\master_cdb_derived.db")


class ValidateGlossaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from catalog import rule_view
        cls.glossary = rule_view(DEFAULT_GLOSSARY)
        cls.schema = json.loads(DEFAULT_SCHEMA.read_text(encoding="utf-8"))

    def test_live_glossary_passes_validation(self) -> None:
        errors, warnings = validate_glossary_data(
            self.glossary,
            schema=self.schema,
            db_path=DB_PATH if DB_PATH.exists() else None,
            require_schema=True,
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_supported_rules_live_glossary(self) -> None:
        self.assertEqual(validate_supported_rule_declarations(self.glossary), [])
        errors, warnings = validate_glossary_data(
            self.glossary, schema=self.schema, require_schema=True,
            require_supported_rules=True,
        )
        self.assertEqual((errors, warnings), ([], []))

    def test_supported_rule_declarations_reject_changed_meta(self) -> None:
        for key in ("template", "slotted_template", "regex", "leak_regex", "tags"):
            for remove in (True, False):
                with self.subTest(key=key, remove=remove):
                    bad = copy.deepcopy(self.glossary)
                    ph = bad["meta"]["placeholder"]
                    if remove:
                        del ph[key]
                    else:
                        ph[key] = "unsupported"
                    errors = validate_supported_rule_declarations(bad)
                    self.assertEqual(len(errors), 1, errors)
                    self.assertIn(f"meta.placeholder.{key}", errors[0])

    def test_supported_rule_tags_are_an_unordered_exact_set(self) -> None:
        good = copy.deepcopy(self.glossary)
        tags = good["meta"]["placeholder"]["tags"]
        tags.reverse()
        self.assertEqual(validate_supported_rule_declarations(good), [])
        for invalid in (["F", "M", "PL", "IT", "F"], ["F", "M", "PL", "IT", []]):
            with self.subTest(tags=invalid):
                good["meta"]["placeholder"]["tags"] = invalid
                self.assertTrue(validate_supported_rule_declarations(good))

    def test_supported_rules_reject_unsupported_rule_sets(self) -> None:
        rule = self.glossary["guardrails"]["forbidden_rhs_patterns"][0]
        for rules in (
            [], [rule, rule], [{**rule, "id": "UNKNOWN"}],
            [{**rule, "pattern": "other"}], None, [{}], ["not an object"],
        ):
            with self.subTest(rules=rules):
                bad = copy.deepcopy(self.glossary)
                bad["guardrails"]["forbidden_rhs_patterns"] = rules
                errors = validate_supported_rule_declarations(bad)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("forbidden_rhs_patterns", errors[0])
        bad = copy.deepcopy(self.glossary)
        del bad["guardrails"]["forbidden_rhs_patterns"]
        self.assertTrue(validate_supported_rule_declarations(bad))

    def test_supported_rule_gate_precedes_candidate_regex_compilation(self) -> None:
        bad = copy.deepcopy(self.glossary)
        bad["guardrails"]["forbidden_rhs_patterns"][0]["pattern"] = "other"
        with patch("validate_glossary.re.compile", side_effect=AssertionError("unexpected regex compile")):
            errors, warnings = validate_glossary_data(bad, require_supported_rules=True)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("forbidden_rhs_patterns", errors[0])
        self.assertEqual(warnings, [])

    def test_supported_rules_legacy_default_is_unchanged(self) -> None:
        trusted = copy.deepcopy(self.glossary)
        trusted["guardrails"]["forbidden_rhs_patterns"][0]["pattern"] = "other"
        errors, warnings = validate_glossary_data(trusted, schema=self.schema, require_schema=True)
        self.assertEqual((errors, warnings), ([], []))
        self.assertTrue(validate_supported_rule_declarations(trusted))

    def test_candidate_conflicts_live_glossary(self) -> None:
        errors, warnings = validate_glossary_data(
            self.glossary, schema=self.schema, require_schema=True,
            require_supported_rules=True, require_unambiguous_candidates=True,
        )
        self.assertEqual((errors, warnings), ([], []))

    def test_candidate_conflict_gated_fixture_preserves_legacy(self) -> None:
        from test_conformance import fixture
        data = fixture("gated_conflict")
        errors, warnings = validate_glossary_data(data, schema=self.schema, require_schema=True)
        self.assertEqual((errors, warnings), ([], []))
        for reverse in (False, True):
            if reverse:
                data["entries"].reverse()
            errors, _ = validate_glossary_data(
                data, schema=self.schema, require_schema=True,
                require_unambiguous_candidates=True,
            )
            self.assertEqual(len(errors), 1, errors)
            self.assertIn("Conflicting equal-priority candidates", errors[0])

    def test_candidate_conflict_modes_contexts_and_precedence(self) -> None:
        first = {
            "id": 1, "category": "character", "jp": "試験", "en": "Test",
            "mode": "auto", "contexts": ["dialogue"],
        }
        second = {**first, "id": 2, "mode": "context_gated"}
        for patch, reject in (
            ({}, True),
            ({"contexts": ["all"]}, True),
            ({"contexts": ["ui"]}, False),
            ({"contexts": ["all", "ui"]}, True),
            ({"category": "nickname"}, False),
            ({"status": "deprecated"}, False),
            ({"mode": "prompt_only"}, False),
            ({"jp": "長い試験"}, False),
            ({"jp": "別名", "aliases_jp": ["試験"]}, True),
        ):
            with self.subTest(patch=patch):
                data = {"entries": [first, {**second, **patch}]}
                errors = validate_candidate_conflicts(data)
                self.assertEqual(bool(errors), reject, errors)
                data["entries"].reverse()
                self.assertEqual(bool(validate_candidate_conflicts(data)), reject)

    def test_candidate_conflict_implicit_all_and_same_entry_alias(self) -> None:
        first = {"id": 1, "category": "character", "jp": "試験", "mode": "context_gated"}
        second = {**first, "id": 2, "contexts": ["profile"]}
        self.assertTrue(validate_candidate_conflicts({"entries": [first, second]}))
        self.assertEqual(
            validate_candidate_conflicts({"entries": [{**first, "aliases_jp": ["試験"]}]}),
            [],
        )

    def test_replacement_chain_and_tombstone_validation(self) -> None:
        from test_conformance import fixture
        base = fixture("base")
        active = {"id": 4902, "category": "term", "jp": "甲", "en": "A"}
        middle = {"id": 4903, "category": "term", "jp": "乙", "en": "B", "status": "deprecated", "replaced_by": 4902}
        start = {"id": 4904, "category": "term", "jp": "丙", "en": "C", "status": "deprecated", "replaced_by": 4903}
        isolated = {"id": 4905, "category": "term", "jp": "丁", "en": "D", "status": "deprecated"}
        for patch, expected in (
            ({}, None),
            ({"replaced_by": 4904}, "replacement cycle"),
            ({"replaced_by": 4903}, "replacement cycle"),
            ({"replaced_by": 99999}, "invalid or missing replaced_by"),
            ({"replaced_by": 4905}, "non-active entry"),
            ({"replaced_by": 4902.0}, "invalid or missing replaced_by"),
        ):
            with self.subTest(patch=patch):
                data = copy.deepcopy(base)
                data["entries"].extend([active, {**middle, **patch}, start, isolated])
                errors, warnings = validate_glossary_data(data, schema=self.schema, require_schema=True)
                self.assertEqual(warnings, [])
                if expected is None:
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(any(expected in error for error in errors), errors)

    def test_replacement_cycle_policy_vector(self) -> None:
        from test_conformance import VECTORS, fixture
        case = next(c for c in VECTORS["policy_cases"] if c["id"] == "replacement-cycle")
        data = fixture(case["fixture"])
        data["entries"].extend(copy.deepcopy(case["input"]["append_entries"]))
        errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
        self.assertEqual(bool(errors), case["expected"]["validation_reject"])
        self.assertTrue(all("replacement cycle" in e for e in errors), errors)

    def test_active_replacement_is_rejected(self) -> None:
        from test_conformance import fixture
        data = fixture("base")
        data["entries"][0]["replaced_by"] = data["entries"][1]["id"]
        errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("only allowed", errors[0])

    def test_voice_reciprocity_and_unit_exclusion_bounds(self) -> None:
        for patch, expected in (
            ({"entity_id": 1002}, "voice reciprocity"),
            ({"exclude_unit_ids": [1000000]}, "6-digit ints"),
            ({"exclude_unit_ids": [99999]}, "6-digit ints"),
            ({"exclude_unit_ids": [100000, 999999]}, None),
        ):
            with self.subTest(patch=patch):
                data = copy.deepcopy(self.glossary)
                data["character_voices"][0].update(patch)
                errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
                if expected is None:
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(any(expected in e for e in errors), errors)
        data = copy.deepcopy(self.glossary)
        voice = data["character_voices"][0]
        entity = next(e for e in data["entries"] if e["id"] == voice["entity_id"])
        del entity["voice_id"]
        errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
        self.assertTrue(any("voice reciprocity" in e for e in errors), errors)

    def test_typed_references_are_not_python_numeric_aliases(self) -> None:
        for bad_value in (True, 1130.0, [], {}):
            with self.subTest(value=bad_value):
                data = copy.deepcopy(self.glossary)
                data["unit_overrides"]["112501"]["entry_id"] = bad_value
                errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
                self.assertTrue(any("entry_id" in e for e in errors), errors)
        for field in ("entity_id", "members"):
            with self.subTest(field=field):
                data = copy.deepcopy(self.glossary)
                entry = next(e for e in data["entries"] if "entity_id" in e) if field == "entity_id" else data["entries"][0]
                entry[field] = [] if field == "entity_id" else [[], True]
                errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
                self.assertTrue(any(field in e for e in errors), errors)

    def test_normalized_display_conflict_is_opt_in(self) -> None:
        from test_conformance import fixture
        data = fixture("base")
        source = next(e for e in data["entries"] if e["id"] == 1903)
        alias = {**source, "id": 1912, "jp": "ア & イ", "en": "Different", "mode": "prompt_only"}
        data["entries"].append(alias)
        errors, _ = validate_glossary_data(data, schema=self.schema, require_schema=True)
        self.assertEqual(errors, [])
        for reverse in (False, True):
            if reverse:
                data["entries"].reverse()
            errors, _ = validate_glossary_data(
                data, schema=self.schema, require_schema=True, require_unambiguous_display=True,
            )
            self.assertEqual(len(errors), 1, errors)
            self.assertIn("Conflicting normalized display", errors[0])
        alias["en"] = source["en"]
        self.assertEqual(validate_display_conflicts(data), [])

    def test_all_snapshot_gates_accept_live_glossary(self) -> None:
        errors, warnings = validate_glossary_data(
            self.glossary, schema=self.schema, require_schema=True,
            require_supported_rules=True, require_unambiguous_candidates=True,
            require_unambiguous_display=True,
        )
        self.assertEqual((errors, warnings), ([], []))

    def test_supported_checks_require_structural_schema(self) -> None:
        errors, _ = validate_glossary_data(self.glossary, require_supported_rules=True)
        self.assertTrue(any("[require-schema]" in e for e in errors), errors)
        bad = copy.deepcopy(self.glossary)
        bad["entries"][0]["contexts"] = [[]]
        errors, _ = validate_glossary_data(
            bad, schema=self.schema, require_supported_rules=True,
            require_unambiguous_candidates=True,
        )
        self.assertTrue(any("[jsonschema]" in e for e in errors), errors)
        bad = copy.deepcopy(self.glossary)
        bad["schema_version"] = 3.0
        errors, _ = validate_glossary_data(bad, schema=self.schema, require_supported_rules=True)
        self.assertTrue(any("integer schema_version" in e for e in errors), errors)

    def test_supported_data_cli_accepts_live_and_rejects_duplicate_keys(self) -> None:
        self.assertEqual(main(["--require-supported-data-checks"]), 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "glossary.json"
            args = ["--require-supported-data-checks", "--glossary", str(path)]
            path.write_text('{"schema_version": 3, "schema_version": 3}', encoding="utf-8")
            self.assertEqual(main(args), 1)
            bad = copy.deepcopy(self.glossary)
            bad["guardrails"]["forbidden_rhs_patterns"][0]["pattern"] = "unsupported"
            path.write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(main(args), 1)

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

    def test_mode_scoped_only_valid_on_variant(self) -> None:
        for cat in ("character", "nickname", "guild", "term"):
            with self.subTest(category=cat):
                bad = copy.deepcopy(self.glossary)
                entry = {
                    "id": 9901,
                    "category": cat,
                    "jp": "試験項目",
                    "en": "Test Item",
                    "mode": "scoped",
                }
                if cat == "character":
                    entry.update({"gender": "F", "pronoun": "she", "gender_status": "verified"})
                bad["entries"].append(entry)
                errors, _ = validate_glossary_data(bad, schema=self.schema, require_schema=True)
                self.assertTrue(any("mode='scoped'" in e or "variant" in e for e in errors), errors)

    def test_identity_fields_optional_on_inanimate_and_prompt_only_nickname(self) -> None:
        good = copy.deepcopy(self.glossary)
        good["entries"].extend(
            [
                {"id": 5999, "category": "variant", "jp": "試験形態", "en": "Test Form", "mode": "scoped"},
                {"id": 3999, "category": "guild", "jp": "試験ギルド", "en": "Test Guild"},
                {"id": 4999, "category": "term", "jp": "試験用語", "en": "Test Term"},
                {"id": 2999, "category": "nickname", "jp": "試験あだ名", "en": "Test Nickname", "mode": "prompt_only"},
            ]
        )
        errors, _ = validate_glossary_data(good, schema=self.schema, require_schema=True)
        self.assertEqual(errors, [])

        # Character & maskable nickname still require gender/pronoun/gender_status
        for cat, mode in (("character", "prompt_only"), ("nickname", "auto"), ("nickname", "context_gated")):
            with self.subTest(category=cat, mode=mode):
                bad = copy.deepcopy(self.glossary)
                bad["entries"].append(
                    {"id": 9902, "category": cat, "jp": "欠落試験", "en": "Missing Test", "mode": mode}
                )
                errors, _ = validate_glossary_data(bad, schema=self.schema, require_schema=True)
                self.assertTrue(errors)

    def test_live_non_playable_units_restored_and_yuuki_reconciled(self) -> None:
        npu = self.glossary.get("non_playable_units", {})
        expected_ids = {
            "190801": "Karin",
            "191201": "Petelgeuse",
            "191501": "Protagonist",
            "191601": "Protagonist",
            "191701": "Protagonist",
            "403101": "Skull Father",
            "403102": "Skull Father",
            "403103": "Skull Father",
            "427101": "Skull Father (Summer)",
            "900001": "Protagonist",
            "900002": "Protagonist",
            "900003": "Protagonist",
            "906802": "Akira",
        }
        self.assertEqual({k: v["display_en"] for k, v in npu.items()}, expected_ids)
        yuuki = next(e for e in self.glossary["entries"] if e["id"] == 1026)
        self.assertNotIn("db_ref", yuuki)

    def test_optional_non_playable_units_validation(self) -> None:
        kyaru_id = next(e["id"] for e in self.glossary["entries"] if e["jp"] == "キャル")
        good = copy.deepcopy(self.glossary)
        good["non_playable_units"] = {
            "906802": {"display_en": "Akira"},
            "191501": {"display_en": "Protagonist"},
            "900001": {"display_en": "Kyaru NPC", "entry_id": kyaru_id, "notes": "Test mapping"},
        }
        errors, _ = validate_glossary_data(good, schema=self.schema, require_schema=True)
        self.assertEqual(errors, [])

        # Bare string values must be rejected (uniform object shape enforced)
        bad_bare = copy.deepcopy(self.glossary)
        bad_bare["non_playable_units"] = {"906802": "Akira"}
        bare_errors, _ = validate_glossary_data(bad_bare, schema=self.schema, require_schema=True)
        self.assertTrue(bare_errors)

        # Deprecation block on entry referenced by non_playable_units
        bad_dep = copy.deepcopy(good)
        for e in bad_dep["entries"]:
            if e["id"] == kyaru_id:
                e["status"] = "deprecated"
        dep_errors, _ = validate_glossary_data(bad_dep, schema=self.schema, require_schema=True)
        self.assertTrue(any("non_playable_units" in e for e in dep_errors))

        # Bad key / missing canonical entry_id
        bad_npu = copy.deepcopy(self.glossary)
        bad_npu["non_playable_units"] = {
            "bad": {"display_en": "Akira"},
            "906802": {"display_en": "Unknown", "entry_id": 999999},
        }
        npu_errors, _ = validate_glossary_data(bad_npu, schema=self.schema, require_schema=True)
        self.assertGreaterEqual(len(npu_errors), 2)

    def test_require_schema_fail_closed_and_warning(self) -> None:
        errors_warn, warnings_only = validate_glossary_data(self.glossary, schema=None, require_schema=False)
        self.assertEqual(errors_warn, [])
        self.assertTrue(any("schema" in w.lower() for w in warnings_only))

        errors_strict, _ = validate_glossary_data(self.glossary, schema=None, require_schema=True)
        self.assertTrue(any("[require-schema]" in e for e in errors_strict))

        real_import = builtins.__import__

        def _deny_jsonschema(name, *args, **kwargs):
            if name == "jsonschema":
                raise ImportError("simulated missing jsonschema")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=_deny_jsonschema):
            e_warn, w_warn = validate_glossary_data(self.glossary, schema=self.schema, require_schema=False)
            self.assertEqual(e_warn, [])
            self.assertTrue(any("jsonschema" in w for w in w_warn))

            e_strict, _ = validate_glossary_data(self.glossary, schema=self.schema, require_schema=True)
            self.assertTrue(any("jsonschema" in e for e in e_strict))

    def test_unit_overrides_consistency_checks(self) -> None:
        # Optional variant_entry_id & custom display_en format are allowed
        good = copy.deepcopy(self.glossary)
        rin_id = good["unit_overrides"]["112501"]["entry_id"]
        good["unit_overrides"]["199999"] = {
            "entry_id": rin_id,
            "base_en": "Rin",
            "display_en": "Rin [Special Custom]",
        }
        good["unit_overrides"]["112501"]["display_en"] = "Rin - Deremas"
        ok_errors, _ = validate_glossary_data(good, schema=self.schema, require_schema=True)
        self.assertEqual(ok_errors, [])

        # Mismatched base_en / variant_en still rejected
        bad = copy.deepcopy(self.glossary)
        bad["unit_overrides"]["112501"]["base_en"] = "WrongRin"
        bad["unit_overrides"]["112501"]["variant_en"] = "WrongVar"
        errors, _ = validate_glossary_data(bad, schema=self.schema, require_schema=True)
        self.assertTrue(any("base_en" in e for e in errors))
        self.assertTrue(any("variant_en" in e for e in errors))

    def test_synthetic_sqlite_db_validation_positive_and_negative(self) -> None:
        mini = {
            "schema_version": 3,
            "meta": copy.deepcopy(self.glossary["meta"]),
            "entries": [
                {
                    "id": 1001,
                    "category": "character",
                    "jp": "ペコリーヌ",
                    "en": "Pecorine",
                    "gender": "F",
                    "pronoun": "she",
                    "gender_status": "verified",
                    "db_ref": {"base_unit_id": 105801},
                },
                {
                    "id": 1130,
                    "category": "character",
                    "jp": "渋谷凛",
                    "aliases_jp": ["リン"],
                    "en": "Rin",
                    "gender": "F",
                    "pronoun": "she",
                    "gender_status": "verified",
                },
                {
                    "id": 3001,
                    "category": "guild",
                    "jp": "美食殿",
                    "en": "Gourmet Guild",
                },
                {
                    "id": 5001,
                    "category": "variant",
                    "jp": "サマー",
                    "en": "Summer",
                    "mode": "scoped",
                },
                {
                    "id": 5033,
                    "category": "variant",
                    "jp": "デレマス",
                    "en": "Deremas",
                    "mode": "scoped",
                },
            ],
            "unit_overrides": {
                "112501": {
                    "entry_id": 1130,
                    "variant_entry_id": 5033,
                    "base_en": "Rin",
                    "variant_en": "Deremas",
                    "display_en": "Rin (Deremas)",
                }
            },
            "non_playable_units": {
                "906802": {"display_en": "Akira"},
            },
            "honorifics": copy.deepcopy(self.glossary["honorifics"]),
            "character_voices": [],
            "guardrails": copy.deepcopy(self.glossary["guardrails"]),
        }

        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "synthetic.db"
            conn = sqlite3.connect(db_file)
            try:
                conn.execute("CREATE TABLE unit_data (unit_id INTEGER PRIMARY KEY, unit_name TEXT)")
                conn.execute("CREATE TABLE unit_profile (unit_id INTEGER PRIMARY KEY, unit_name TEXT, guild TEXT)")
                conn.executemany(
                    "INSERT INTO unit_data (unit_id, unit_name) VALUES (?, ?)",
                    [
                        (105801, "ペコリーヌ"),
                        (107501, "ペコリーヌ（サマー）"),
                        (112501, "リン（デレマス）"),
                        (906802, "アキラ"),
                    ],
                )
                conn.executemany(
                    "INSERT INTO unit_profile (unit_id, unit_name, guild) VALUES (?, ?, ?)",
                    [
                        (105801, "ペコリーヌ", "美食殿"),
                        (107501, "ペコリーヌ（サマー）", "美食殿"),
                        (112501, "リン（デレマス）", "？？？"),
                    ],
                )
                conn.commit()
            finally:
                conn.close()

            # Positive pass
            ok_errors, ok_warnings = validate_glossary_data(
                mini, schema=self.schema, db_path=db_file, require_schema=True
            )
            self.assertEqual(ok_errors, [])
            self.assertEqual(ok_warnings, [])

            # Negative: missing guild, missing variant, missing override unit_id
            conn = sqlite3.connect(db_file)
            try:
                conn.execute("DELETE FROM unit_data WHERE unit_id = 112501")
                conn.execute(
                    "INSERT INTO unit_profile (unit_id, unit_name, guild) VALUES (?, ?, ?)",
                    (199901, "ペコリーヌ（未知形態）", "未登録ギルド"),
                )
                conn.commit()
            finally:
                conn.close()

            bad_errors, warnings = validate_glossary_data(
                mini, schema=self.schema, db_path=db_file, require_schema=True
            )
            self.assertTrue(any("未知形態" in w for w in warnings), warnings)
            self.assertFalse(any("未知形態" in e for e in bad_errors), bad_errors)
            self.assertTrue(any("未登録ギルド" in e for e in bad_errors), bad_errors)
            self.assertTrue(any("unit_overrides['112501']" in e for e in bad_errors), bad_errors)


if __name__ == "__main__":
    unittest.main()
