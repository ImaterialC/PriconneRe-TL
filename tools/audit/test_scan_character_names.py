import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import scan_character_names as s


POLICY_ROWS = {
    "Kyaru": ["キャル"], "Kuuka": ["クウカ", "空花"], "Kyouka": ["キョウカ"],
    "Quria": ["クリア"], "Riri": ["リリ"], "Wurm": ["ヴルム"], "Lului": ["ルルィ"],
    "Kanon": ["カノン"], "Kururu": ["クルル"], "Tia": ["ティア"], "Nebbia": ["ネビア"],
    "Illya": ["イリヤ"], "Nephi Nela": ["ネフィ＝ネラ"], "Ho-oh": ["ホウオウ"],
    "Lou": ["ルゥ"], "Naana": ["ナーナ"], "Erika": ["エリカ"], "Emi": ["エミィ"],
    "Euros": ["エウロス"], "Liza Freyja": ["リーザ・フレイヤ"], "Ryuuji": ["リュウジ"],
}
POLICY = "## Explicit spelling decisions\n" + "".join(
    f"| {jp} | {en} | |\n" for en, forms in POLICY_ROWS.items() for jp in forms
) + "\n## Other\n"


class ScannerTests(unittest.TestCase):
    def rows(self, line, path=s.TEXT + "sample.txt"):
        return s.findings(path, 1, line, POLICY_ROWS)[1]

    def test_policy(self):
        self.assertEqual(s.load_policy(POLICY), POLICY_ROWS)
        with self.assertRaises(ValueError):
            s.load_policy(POLICY.replace("Kyaru", "Karyl"))

    def test_exact_and_unrecognized(self):
        self.assertEqual(self.rows("ルルィ=Rurui")[0]["kind"], "exact_key_candidate")
        self.assertEqual(self.rows("ルルィ=Unknown")[0]["kind"], "exact_key_unrecognized_review")
        self.assertEqual(self.rows("ルルィ=Lului"), [])

    def test_ordinary_words_and_notes(self):
        self.assertEqual(self.rows("ゲームクリア=Clear the game")[0]["kind"],
                         "protected_game_term_review")
        self.assertEqual(self.rows("クリアちゃん！=CLEAR!")[0]["kind"], "context_review")
        self.assertEqual(self.rows(r"クルル=Kururu\n(TLNote: official Cleuru)")[0]["kind"],
                         "protected_translator_note_review")
        self.assertEqual(self.rows("るるいえ=R'lyeh"), [])
        self.assertEqual(self.rows("ネラちゃん=Nella-chan"), [])

    def test_spans_and_repeated_names(self):
        line = r"クウカと空花=Kuka\nKuka"
        rows = self.rows(line)
        self.assertEqual(len(rows), 2)
        rhs = line.split("=", 1)[1]
        self.assertEqual([rhs[r["rhs_start"]:r["rhs_end"]] for r in rows], ["Kuka", "Kuka"])
        self.assertEqual(self.rows("キャル=Karylic")[0]["kind"], "exact_key_unrecognized_review")

    def test_record_types(self):
        self.assertEqual(self.rows(r'r:"キャル"=Karyl'), [])
        self.assertEqual(self.rows("// キャル=Karyl"), [])
        self.assertEqual(s.separator(r"a\=b=c"), 4)
        self.assertEqual(s.separator(r"a\\=b"), 3)
        self.assertEqual(self.rows("Wyrm's Birthday")[0]["kind"], "heading_review")
        self.assertEqual(self.rows("キャル=Karyl;Kyaru", s.ALIAS)[0]["kind"],
                         "alias_primary_order_review")
        self.assertEqual(self.rows("ルルィ=Rurui", s.ALIAS)[0]["kind"],
                         "alias_canonical_absent_review")

    def test_extra_leads_and_name_scope(self):
        self.assertEqual(self.rows("リーザ=Lisa")[0]["kind"], "short_name_lead_review")
        self.assertEqual(self.rows("春咲=Harusaki Hiyori")[0]["expected"], "Harusaki")
        self.assertTrue(self.rows("莉々ちゃん=Lily")[0]["unverified_source_alias"])

    def test_pinned_git_integration_and_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            def run(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args],
                                               stderr=subprocess.PIPE)
            run("init")
            run("config", "user.email", "fixture@example.invalid")
            run("config", "user.name", "Fixture")
            def put(name, content):
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                return path
            source = put(s.TEXT + "sample.txt", "ルルィ=Rurui\r\n".encode())
            put(s.TEXT + "invalid.txt", b"\xff")
            put(s.ALIAS, "キャル=Karyl;Kyaru\n".encode())
            put(s.POLICY_PATH, POLICY.encode())
            run("add", ".")
            run("commit", "-m", "fixture")
            sha = run("rev-parse", "HEAD").decode().strip()
            source.write_bytes(b"dirty working tree")
            before = run("status", "--porcelain")
            out = root / "report"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(s.scan(repo, sha, sha, out), 2)
            self.assertEqual(source.read_bytes(), b"dirty working tree")
            self.assertEqual(run("status", "--porcelain"), before)
            summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["coverage"]["text_scanned"], 1)
            self.assertEqual(summary["coverage"]["text_failed"], 1)
            self.assertFalse(summary["complete_text_read"])
            findings = (out / "findings.jsonl").read_text(encoding="utf-8")
            self.assertIn("Rurui", findings)
            self.assertNotIn("dirty working tree", findings)
            with self.assertRaises(ValueError):
                s.scan(repo, sha, sha, repo / "report")
            with self.assertRaises(FileExistsError):
                s.scan(repo, sha, sha, out)


if __name__ == "__main__":
    unittest.main()
