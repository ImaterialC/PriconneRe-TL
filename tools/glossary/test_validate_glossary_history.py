"""Offline temporal glossary tests; snapshots are synthetic unless named live."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from validate_glossary_history import load_snapshot, main, validate_history

LIVE = Path(__file__).resolve().parents[2] / "docs" / "glossary" / "glossary.json"


def snapshot():
    return {
        "schema_version": 3,
        "entries": [
            {"id": 1, "category": "term", "jp": "甲", "en": "Alpha"},
            {"id": 2, "category": "term", "jp": "乙", "en": "Beta", "status": "deprecated"},
        ],
    }


class HistoryTests(unittest.TestCase):
    def test_unchanged_and_new_ids(self):
        base = snapshot()
        candidate = copy.deepcopy(base)
        candidate["entries"].append({"id": 3, "category": "term", "jp": "丙", "en": "Gamma"})
        candidate["entries"].reverse()
        self.assertEqual(validate_history(base, candidate), ([], []))

    def test_live_snapshot_is_reflexively_valid(self):
        live = load_snapshot(LIVE)
        self.assertEqual(validate_history(live, live), ([], []))

    def test_removal_of_active_or_deprecated_id_is_rejected(self):
        for index in (0, 1):
            with self.subTest(index=index):
                candidate = snapshot()
                removed = candidate["entries"].pop(index)["id"]
                errors, _ = validate_history(snapshot(), candidate)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"Published ID {removed} removed", errors[0])

    def test_tombstone_is_monotonic_including_implicit_active(self):
        for explicit in (True, False):
            with self.subTest(explicit=explicit):
                candidate = snapshot()
                if explicit:
                    candidate["entries"][1]["status"] = "active"
                else:
                    del candidate["entries"][1]["status"]
                errors, _ = validate_history(snapshot(), candidate)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("reactivated", errors[0])

    def test_deprecation_and_spelling_correction_are_reviewable(self):
        candidate = snapshot()
        candidate["entries"][0].update(status="deprecated", en="Alfa")
        errors, warnings = validate_history(snapshot(), candidate)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2, warnings)
        self.assertTrue(any("status changed" in w for w in warnings))
        self.assertTrue(any("(en)" in w for w in warnings))

    def test_identity_reparent_and_successor_changes_are_reported(self):
        candidate = snapshot()
        candidate["entries"][0].update(category="nickname", entity_id=3, surface_role="alias")
        candidate["entries"][1]["replaced_by"] = 3
        candidate["entries"].append({"id": 3, "category": "term", "jp": "丙", "en": "Gamma"})
        errors, warnings = validate_history(snapshot(), candidate)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2, warnings)
        self.assertTrue(any("category" in w and "entity_id" in w for w in warnings))
        self.assertTrue(any("replaced_by" in w for w in warnings))

    def test_invalid_base_or_candidate_fails_closed(self):
        for side in (0, 1):
            for patch in ({"id": True}, {"id": 1.0}, {"id": []}, {"id": 2}, {"status": []}):
                with self.subTest(side=side, patch=patch):
                    pair = [snapshot(), snapshot()]
                    pair[side]["entries"][0].update(patch)
                    errors, warnings = validate_history(*pair)
                    self.assertTrue(errors)
                    self.assertEqual(warnings, [])
                    self.assertIn("trusted base" if side == 0 else "candidate", errors[0])

    def test_missing_or_invalid_snapshot_shape(self):
        for invalid in ({}, {"schema_version": 3, "entries": []}, {"schema_version": 3.0, "entries": [{}]}):
            with self.subTest(invalid=invalid):
                self.assertTrue(validate_history(invalid, snapshot())[0])
                self.assertTrue(validate_history(snapshot(), invalid)[0])

    def test_cli_duplicate_keys_and_missing_file_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "base.json"
            candidate = Path(directory) / "candidate.json"
            base.write_text(json.dumps(snapshot()), encoding="utf-8")
            candidate.write_text(json.dumps(snapshot()), encoding="utf-8")
            args = ["--base", str(base), "--candidate", str(candidate)]
            self.assertEqual(main(args), 0)
            candidate.write_text('{"schema_version": 3, "entries": [{"id": 1, "id": 2}]}', encoding="utf-8")
            self.assertEqual(main(args), 1)
            candidate.unlink()
            self.assertEqual(main(args), 1)

    def test_cli_hard_failure_and_review_only_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / "base.json"
            candidate = Path(directory) / "candidate.json"
            base.write_text(json.dumps(snapshot()), encoding="utf-8")
            args = ["--base", str(base), "--candidate", str(candidate)]
            changed = snapshot()
            changed["entries"][0]["en"] = "Alfa"
            candidate.write_text(json.dumps(changed), encoding="utf-8")
            self.assertEqual(main(args), 0)
            changed["entries"].pop()
            candidate.write_text(json.dumps(changed), encoding="utf-8")
            self.assertEqual(main(args), 1)


if __name__ == "__main__":
    unittest.main()
