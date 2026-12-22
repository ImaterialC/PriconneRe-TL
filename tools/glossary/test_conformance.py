#!/usr/bin/env python3
"""Offline synthetic conformance for CONTRACT.md revision 2.

Only v4-reference-1 is executed here. Safe/Misora/lifecycle expectations are
portable specifications, not reference-engine capabilities or passing tests.
"""

from __future__ import annotations

import copy
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import sys
import unittest

from glossary_placeholder import GlossaryPlaceholderEngine
from unit_name_composer import UnitNameComposer
from validate_glossary import validate_glossary_data

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "glossary"
PROFILE = "v4-reference-1"
BASE = "v3-reference-1"
VECTORS = json.loads((DOCS / "conformance_vectors.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((DOCS / "glossary.schema.json").read_text(encoding="utf-8"))


def _load_scanner():
    spec = importlib.util.spec_from_file_location(
        "_conformance_xunity", ROOT / ".github" / "scripts" / "validate_xunity.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load pinned XUnity scanner")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


SCANNER = _load_scanner()


def fixture(name):
    definition = VECTORS["fixtures"][name]
    if "extends" not in definition:
        return copy.deepcopy(definition)
    data = fixture(definition["extends"])
    data["entries"].extend(copy.deepcopy(definition["append_entries"]))
    return data


class ConformanceTests(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(VECTORS["format_version"], 1)
        self.assertEqual(VECTORS["contract_revision"], 2)
        cases = VECTORS["cases"]
        policy = VECTORS["policy_cases"]
        self.assertTrue(cases and policy)
        ids = [case["id"] for case in cases + policy]
        self.assertEqual(len(ids), len(set(ids)))
        for case in cases:
            self.assertIn(BASE, case["expected"])
            self.assertIn(case["op"], {"substitute", "verify", "compose", "scan"})
            self.assertIn(case["fixture"], VECTORS["fixtures"])
            if case["op"] == "verify":
                self.assertIn("expected_substitution", case)
        self.assertTrue(any(len(case["expected"]) > 1 for case in cases))

    def test_synthetic_fixtures_are_schema_valid(self):
        for name in VECTORS["fixtures"]:
            with self.subTest(fixture=name):
                errors, warnings = validate_glossary_data(
                    fixture(name), schema=SCHEMA, require_schema=True
                )
                self.assertEqual(errors, [])
                self.assertEqual(warnings, [])

    def _assert_mask(self, result, expected):
        if "masked_jp" in expected:
            self.assertEqual(result.masked_jp, expected["masked_jp"])
        self.assertEqual([asdict(item) for item in result.ledger], expected["ledger"])
        if "active_unmasked_ids" in expected:
            self.assertEqual(
                [term["id"] for term in result.active_unmasked_terms],
                expected["active_unmasked_ids"],
            )
        if "stutter_skips" in expected:
            self.assertEqual([list(item) for item in result.stutter_skips], expected["stutter_skips"])

    def test_reference_vectors(self):
        for case in VECTORS["cases"]:
            with self.subTest(case=case["id"], profile=PROFILE):
                self._run_reference(case)

    def _run_reference(self, case):
        data = fixture(case["fixture"])
        inp = case["input"]
        expected = case["expected"].get(PROFILE, case["expected"][BASE])
        if case.get("reverse_entries") or inp.get("reverse_entries"):
            data["entries"].reverse()
        if "entry_patch" in inp:
            patch = inp["entry_patch"]
            entry = next(item for item in data["entries"] if item["id"] == patch["id"])
            entry.update(patch)
        op = case["op"]
        if op == "scan":
            findings = SCANNER.scan_bytes(
                "src/BepInEx/Translation/en/Text/Synthetic.txt",
                inp["line"].encode("utf-8"),
            )
            self.assertEqual(sum(f.code == "XU003" for f in findings), expected["xu003_count"])
            return
        if op == "compose":
            composer = UnitNameComposer(data)
            self.assertEqual(composer.compose(inp["jp"], inp.get("unit_id")), expected["display_en"])
            return

        engine = GlossaryPlaceholderEngine(data)
        context = inp.get("context", "dialogue")
        options = {"context": context, "is_regex_line": inp.get("is_regex_line", False)}
        if "active_entity_ids" in inp:
            options["active_entity_ids"] = set(inp["active_entity_ids"])
        if expected.get("error") == "ValueError":
            with self.assertRaises(ValueError):
                engine.substitute(inp["source"], **options)
            return
        result = engine.substitute(inp["source"], **options)
        if op == "substitute":
            self._assert_mask(result, expected)
            return
        self._assert_mask(result, case["expected_substitution"])
        report = engine.verify_and_restore(
            inp["output"],
            result.ledger,
            context=context,
            speaker_id=inp.get("speaker_id"),
            active_unmasked_terms=result.active_unmasked_terms,
            stutter_skips=result.stutter_skips,
        )
        self.assertEqual(report.status, expected["status"])
        self.assertEqual(report.restored_en, expected["restored_en"])
        if "avoid_warning_count" in expected:
            self.assertEqual(len(report.avoid_warnings), expected["avoid_warning_count"])

    def test_non_reference_expectations_are_not_executed(self):
        explicit = sum(
            len(set(case["expected"]) - {PROFILE, BASE}) for case in VECTORS["cases"]
        ) + len(VECTORS["policy_cases"])
        self.skipTest(
            f"{explicit} non-reference expectations are specification-only; "
            "run independent consumer/validator adapters before claiming conformance"
        )


if __name__ == "__main__":
    unittest.main()
