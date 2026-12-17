#!/usr/bin/env python3
"""Standard-library regression tests for validate_xunity.py."""

from __future__ import annotations

import importlib.util
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("validate_xunity.py")
SPEC = importlib.util.spec_from_file_location("validate_xunity", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = validator
SPEC.loader.exec_module(validator)


class XUnityValidatorTests(unittest.TestCase):
    def test_headings_blank_lines_and_escaped_newlines_are_accepted(self):
        content = (
            "Event title\n\n"
            "Opening\n"
            "日本語の行\\n次の行=English line\\nnext line\n"
        ).encode("utf-8")
        self.assertEqual([], validator.scan_bytes("sample.txt", content))

    def test_escaped_rhs_equals_is_accepted(self):
        content = r"日本語=English \= literal equals".encode("utf-8")
        self.assertEqual([], validator.scan_bytes("sample.txt", content))

    def test_fullwidth_equals_is_not_an_ascii_delimiter(self):
        content = "日本語＝English".encode("utf-8")
        self.assertEqual([], validator.scan_bytes("sample.txt", content))

    def test_new_unescaped_rhs_equals_is_detected(self):
        content = "日本語=English = extra".encode("utf-8")
        findings = validator.scan_bytes("sample.txt", content)
        self.assertEqual(1, len(findings))
        self.assertEqual("XU002", findings[0].code)

    def test_odd_backslash_escapes_equals_but_even_backslash_does_not(self):
        escaped = validator.scan_bytes("sample.txt", r"日本語=English \\\= literal".encode("utf-8"))
        unescaped = validator.scan_bytes("sample.txt", r"日本語=English \\= literal".encode("utf-8"))
        self.assertEqual([], escaped)
        self.assertEqual(1, len(unescaped))

    def test_historical_rhs_equals_survives_translation_text_edit(self):
        baseline = validator.scan_bytes(
            "sample.txt",
            r"日本語=Lisa translation ...=TP 250 Up".encode("utf-8"),
        )
        candidate = validator.scan_bytes(
            "sample.txt",
            r"日本語=Liza translation ...=TP 250 Up".encode("utf-8"),
        )
        new, retained, resolved = validator.compare_findings(baseline, candidate)
        self.assertEqual([], new)
        self.assertEqual(1, len(retained))
        self.assertEqual([], resolved)

    def test_invalid_utf8_is_detected(self):
        findings = validator.scan_bytes("sample.txt", b"JP=English\nBad=\xff\n")
        self.assertEqual(1, len(findings))
        self.assertEqual("XU001", findings[0].code)
        self.assertEqual("ff", findings[0].fingerprint[1])

    def test_preexisting_invalid_utf8_is_suppressed_but_new_one_fails(self):
        baseline = validator.scan_bytes("sample.txt", b"JP=English\nBad=\xff\n")
        unchanged = validator.scan_bytes("sample.txt", b"JP=English updated\nBad=\xff\n")
        new, retained, _ = validator.compare_findings(baseline, unchanged)
        self.assertEqual([], new)
        self.assertEqual(1, len(retained))

        clean_baseline = validator.scan_bytes("sample.txt", b"JP=English\n")
        introduced = validator.scan_bytes("sample.txt", b"JP=English\nBad=\xff\n")
        new, _, _ = validator.compare_findings(clean_baseline, introduced)
        self.assertEqual(1, len(new))
        self.assertEqual("XU001", new[0].code)

    def test_invalid_utf8_relocation_between_records_is_new(self):
        baseline = validator.scan_bytes("sample.txt", b"A=\xff\nB=ok\n")
        candidate = validator.scan_bytes("sample.txt", b"A=ok\nB=\xff\n")
        self.assertEqual((1, 0, 1), tuple(map(len, validator.compare_findings(baseline, candidate))))

    def test_invalid_utf8_relocation_between_duplicate_keys_is_new(self):
        baseline = validator.scan_bytes("sample.txt", b"JP=\xff\nJP=ok\n")
        candidate = validator.scan_bytes("sample.txt", b"JP=ok\nJP=\xff\n")
        self.assertEqual((1, 0, 1), tuple(map(len, validator.compare_findings(baseline, candidate))))

    def test_duplicate_key_rhs_relocation_is_new(self):
        baseline = validator.scan_bytes("sample.txt", b"JP=first=bad\nJP=second\n")
        candidate = validator.scan_bytes("sample.txt", b"JP=first\nJP=second=bad\n")
        self.assertEqual((1, 0, 1), tuple(map(len, validator.compare_findings(baseline, candidate))))

    def test_unrelated_insertions_preserve_historical_occurrences(self):
        baseline = validator.scan_bytes("sample.txt", b"JP=first\nJP=second=bad\nBad=\xff\n")
        candidate = validator.scan_bytes("sample.txt", b"Heading\nOther=ok\nJP=first\nJP=updated=bad\nBad=\xff\n")
        self.assertEqual((0, 2, 0), tuple(map(len, validator.compare_findings(baseline, candidate))))

    def test_blob_read_failure_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self._make_repo(repo)
            self._git(repo, "commit", "--allow-empty", "-m", "base")
            with self.assertRaisesRegex(RuntimeError, "could not read Git blob.*missing.txt"):
                validator._read_blob(repo, "HEAD", "missing.txt")

    def test_failed_candidate_blob_read_returns_infrastructure_error(self):
        from unittest.mock import patch
        from contextlib import redirect_stderr
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self._make_repo(repo)
            translation = repo / validator.TRANSLATION_ROOT / "sample.txt"
            translation.parent.mkdir(parents=True)
            translation.write_bytes(b"JP=ok\n")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "base")
            base = self._git(repo, "rev-parse", "HEAD")
            translation.write_bytes(b"JP=bad=extra\n")
            self._git(repo, "commit", "-am", "head")
            head = self._git(repo, "rev-parse", "HEAD")
            real_read = validator._read_blob

            def read_blob(root, commit, path):
                if commit == head:
                    raise RuntimeError("simulated candidate blob failure")
                return real_read(root, commit, path)

            stderr = StringIO()
            with patch.object(validator, "_read_blob", side_effect=read_blob), redirect_stdout(StringIO()), redirect_stderr(stderr):
                result = validator.main(["--repo-dir", str(repo), "--base-ref", base, "--head-ref", head])
            self.assertEqual(2, result)
            self.assertIn("simulated candidate blob failure", stderr.getvalue())

    def test_only_translation_text_txt_paths_are_in_scope(self):
        self.assertTrue(
            validator._is_translation_file(
                "src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt"
            )
        )
        self.assertFalse(
            validator._is_translation_file(
                "src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt.bak"
            )
        )
        self.assertFalse(
            validator._is_translation_file(
                "src/BepInEx/Translation/en/Other/metadata.txt"
            )
        )

    def _make_repo(self, root: Path):
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "Validator Test"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "validator@example.invalid"], check=True)

    def _git(self, root: Path, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ).stdout.strip()

    def test_git_diff_scopes_validation_to_changed_translation_txt_files(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self._make_repo(repo)
            translation = repo / "src/BepInEx/Translation/en/Text/Event/sample.txt"
            other = repo / "src/BepInEx/Translation/en/Other/metadata.txt"
            translation.parent.mkdir(parents=True)
            other.parent.mkdir(parents=True)
            translation.write_text("Header\n日本語=Lisa text=TP 250 Up\n", encoding="utf-8")
            other.write_text("metadata", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "base")
            base = self._git(repo, "rev-parse", "HEAD")

            translation.write_text("Header\n日本語=Liza text=TP 250 Up\n", encoding="utf-8")
            other.write_text("metadata updated", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "candidate")
            head = self._git(repo, "rev-parse", "HEAD")

            changed = validator.changed_translation_files(repo, base, head)
            self.assertEqual(1, len(changed))
            self.assertEqual("src/BepInEx/Translation/en/Text/Event/sample.txt", changed[0].head_path)

            output = StringIO()
            with redirect_stdout(output):
                result = validator.validate(repo, base, head)
            self.assertEqual(0, result)
            self.assertIn("historical=1", output.getvalue())
            self.assertIn("new=0", output.getvalue())

    def test_new_translation_file_finding_fails_and_rename_tracks_baseline_path(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self._make_repo(repo)
            original = repo / "src/BepInEx/Translation/en/Text/Event/original.txt"
            original.parent.mkdir(parents=True)
            original.write_text("Header\n日本語=English\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "base")
            base = self._git(repo, "rev-parse", "HEAD")

            added = repo / "src/BepInEx/Translation/en/Text/Event/new.txt"
            added.write_text("日本語=English = new error\n", encoding="utf-8")
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "add invalid translation")
            bad_head = self._git(repo, "rev-parse", "HEAD")
            output = StringIO()
            with redirect_stdout(output):
                result = validator.validate(repo, base, bad_head)
            self.assertEqual(1, result)
            self.assertIn("XU002", output.getvalue())

            self._git(repo, "mv", str(added.relative_to(repo)), "src/BepInEx/Translation/en/Text/Event/renamed.txt")
            self._git(repo, "commit", "-m", "rename translation")
            renamed_head = self._git(repo, "rev-parse", "HEAD")
            changed = validator.changed_translation_files(repo, bad_head, renamed_head)
            self.assertEqual(1, len(changed))
            self.assertEqual("src/BepInEx/Translation/en/Text/Event/new.txt", changed[0].base_path)
            self.assertEqual("src/BepInEx/Translation/en/Text/Event/renamed.txt", changed[0].head_path)

    def test_comparison_uses_merge_base_when_master_moves_after_branch_fork(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            self._make_repo(repo)
            translation = repo / "src/BepInEx/Translation/en/Text/Event/sample.txt"
            translation.parent.mkdir(parents=True)
            translation.write_text(
                "Header\n日本語=old translation = historical suffix\nOther=before\n",
                encoding="utf-8",
            )
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "common base")
            base_branch = self._git(repo, "branch", "--show-current")
            self._git(repo, "checkout", "-b", "feature")

            self._git(repo, "checkout", base_branch)
            translation.write_text(
                "Header\n日本語=old translation \\= historical suffix\nOther=before\n",
                encoding="utf-8",
            )
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "fix historical finding on base")
            current_base = self._git(repo, "rev-parse", "HEAD")

            self._git(repo, "checkout", "feature")
            translation.write_text(
                "Header\n日本語=old translation = historical suffix\nOther=changed by feature\n",
                encoding="utf-8",
            )
            self._git(repo, "add", ".")
            self._git(repo, "commit", "-m", "unrelated translation edit")
            feature_head = self._git(repo, "rev-parse", "HEAD")

            output = StringIO()
            with redirect_stdout(output):
                result = validator.validate(repo, current_base, feature_head)
            self.assertEqual(0, result)
            self.assertIn("historical=1", output.getvalue())
            self.assertIn("new=0", output.getvalue())
            self.assertIn("Comparison baseline (merge-base)", output.getvalue())

    def test_invalid_utf8_does_not_hide_a_new_rhs_delimiter_on_the_same_line(self):
        content = b"Japanese=\xff value = extra\n"
        findings = validator.scan_bytes("sample.txt", content)
        self.assertEqual({"XU001", "XU002"}, {finding.code for finding in findings})

    def test_leaked_glossary_placeholder_tokens_are_detected(self):
        content = (
            "A=Hello [[G_F_1001]]!\n"
            "B=Hi [[G_F_1003:chan]]!\n"
            "C=Broken [[G_ remnant\n"
            "D=Stripped G_M_1033 leak\n"
            "E=Stripped slotted G_F_1003:chan leak\n"
            "F=Hello [[g_f_1001]]!\n"
            "G=Hi [[g_f_1003:chan]]!\n"
            "H=Broken [[g_ remnant\n"
            "I=Stripped g_m_1033 leak\n"
            "J=Stripped slotted g_f_1003:chan leak\n"
        ).encode("utf-8")
        findings = validator.scan_bytes("sample.txt", content)
        self.assertEqual(10, len(findings))
        self.assertTrue(all(f.code == "XU003" for f in findings))

    def test_leak_regex_parity_with_glossary_and_placeholder_engine(self):
        import json

        repo_root = Path(__file__).resolve().parents[2]
        glossary = json.loads(
            (repo_root / "docs" / "glossary" / "glossary.json").read_text(encoding="utf-8")
        )
        glossary_leak_regex = glossary["meta"]["placeholder"]["leak_regex"]
        self.assertEqual(validator.PLACEHOLDER_LEAK_RE.pattern, glossary_leak_regex)

        sys.path.insert(0, str(repo_root / "tools" / "glossary"))
        import glossary_placeholder

        self.assertEqual(validator.PLACEHOLDER_LEAK_RE.pattern, glossary_placeholder.LEAK_RE.pattern)

    def test_non_placeholder_prose_does_not_trigger_xu003(self):
        content = (
            "A=Clean text with [FF0000]color[-] and {playername}\n"
            "B=Code G_12 or BIG_F_1001 or G_F_100 should pass\n"
        ).encode("utf-8")
        self.assertEqual([], validator.scan_bytes("sample.txt", content))


if __name__ == "__main__":
    unittest.main(verbosity=2)
