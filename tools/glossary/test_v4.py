"""Native v4 regression checks, independent of game assets and network access."""
import json
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from tools.glossary.catalog import ROOT, domains, read_json, rule_view
from tools.glossary.units import resolve, changes, parts
from tools.glossary.worker import Assignment


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "catalog"
        shutil.copytree(ROOT, self.root)

    def update(self, name, mutate):
        path = self.root / (name + ".json")
        data = read_json(path)
        mutate(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")

    def test_manifest(self):
        path = self.root / "manifest.json"
        baseline = read_json(path)
        for invalid in [dict(baseline, schema_version=3), {}, [], dict(baseline, files=[])]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                path.write_text(json.dumps(invalid))
                domains(root=self.root)
        for target in ("../terms.json", "characters.json", "manifest.json", "D:/temp.json"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                path.write_text(json.dumps(dict(baseline, files=dict(baseline["files"], terms=target))))
                domains(root=self.root)
        path.write_text('{"schema_version":4,"schema_version":4}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            domains(root=self.root)

    def test_domain_isolation(self):
        (self.root / "characters.json").unlink()
        self.assertEqual(domains("locations", root=self.root)["locations"][0]["en"], "Landosol")
        with self.assertRaises(FileNotFoundError):
            rule_view(self.root)

    def test_reject_duplicate_and_split_ownership(self):
        for patch in ({"voice_id": "legacy"}, {"db_ref": {}}, {"id": 1002}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                shutil.copy(ROOT / "characters.json", self.root)
                self.update("characters", lambda rows: rows[0].update(patch))
                rule_view(self.root)

    def test_reject_bad_unit_graph(self):
        for uid, eid in [("427101", 1001), ("777777", 1055), ("bad", 1001), ("100901", 999999)]:
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                shutil.copy(ROOT / "units.json", self.root)
                self.update("units", lambda u: u["references"].update({uid: eid}))
                rule_view(self.root)

    def test_prompt_growth_and_identity(self):
        def payload():
            a = Assignment(self.root)
            a.add(1, "ランドソル")
            a.add(2, "シグルド", speaker=1055)
            a.add(3, "シグルド", speaker=1055)
            return json.loads(a.payload())
        initial = payload()
        self.assertEqual(set(initial["speakers"]), {"1055"})
        self.assertEqual(initial["terms"]["2098"][1], "Sigurd")
        self.assertEqual(initial["terms"]["4001"][1], "Landosol")
        self.assertNotIn("speaker", initial["lines"]["1"])
        self.update("characters", lambda rows: rows[0]["voice"].update(tone="unrelated" * 500))
        self.assertEqual(initial, payload())

    def test_competing_match_is_not_silently_selected(self):
        self.update("characters", lambda rows: rows.append(dict(rows[0], id=1998, voice=None)))
        self.update("characters", lambda rows: rows[-1].pop("voice"))
        with self.assertRaises(ValueError):
            Assignment(self.root)

    def test_group_and_gaps(self):
        snapshot = {"units": {"180901": {"owner": 1140}, "113201": {"owner": 1055}},
                    "comment_members": {"180901": {"121701": 1045, "121801": 1078}}}
        a = Assignment(self.root, snapshot)
        a.add(1, "こんにちは", unit=180901, comment_target=121701)
        a.add(2, "こんにちは", unit=180901, comment_target=121801)
        a.add(3, "こんにちは", unit=180901, comment_target=999999)
        a.add(4, "こんにちは", unit=113201, speaker=1045)
        a.add(5, "こんにちは")
        self.assertEqual([line.get("speaker") for line in a.prompt["lines"].values()],
                         [1045, 1078, 1140, None, None])
        self.assertNotIn("tone", a.prompt["speakers"][1140])
        self.assertEqual(len(a.gaps), 2)
        self.update("characters", lambda rows: next(r for r in rows if r["id"] == 1055).pop("voice"))
        a = Assignment(self.root, snapshot)
        for i in range(2):
            a.add(i, "こんにちは", unit=113201)
            self.assertEqual(a.prompt["lines"][i]["speaker"], 1055)
        self.assertEqual(a.gaps, {("character", 1055): "missing guidance"})

    def test_fixer(self):
        a = Assignment()
        fixed = a.fix_name(1, "キャル", "Karyl")
        self.assertEqual(fixed, dict(line=1, value="Kyaru", before="Karyl"))
        self.assertNotIn("before", a.fix_name(1, "キャル", fixed["value"]))
        self.assertEqual(a.fix_name(2, "ユキ", "Yuki"), dict(line=2, value="Yuki"))
        self.assertIn("flag", a.fix_name(3, "ユウキ", "Yuki"))
        for jp in ("r:キャル", "sr:キャル", "<b>キャル</b>", "キャルちゃん"):
            self.assertEqual(a.fix_name(4, jp, "Karyl")["value"], "Karyl")
        a.add(5, "マホ")
        self.assertTrue(a.finish(5, "マホ", "Maho")["flags"])
        self.assertFalse(a.prompt["speakers"])

    def test_restoration(self):
        a = Assignment()
        key = r"<b>キャルさん</b>\n{0}"
        a.add(1, key, context="ui")
        masked = a.prompt["lines"][1]["text"]
        token = "[[G_F_1001:san]]"
        for bad in [masked.replace(token, ""), masked.replace("</b>", ""), masked + "=",
                    masked.replace(r"\n", ""), masked.replace("{0}", "{1}"), masked + token]:
            self.assertIn("hold", a.finish(1, key, bad))
        self.assertIn("hold", a.finish(1, key + "!", masked))
        a.add(2, "キャルさん")
        self.assertEqual(a.finish(2, "キャルさん", token + "-san-sama; Kyaru-san-san")["value"],
                         "Kyaru-san-sama; Kyaru-san-san")
        with self.assertRaises(ValueError):
            a.add("2", "duplicate JSON key")

    def test_collab_labels(self):
        a = Assignment()
        for label, en in [("リン（デレマス）", "Rin (Deremas)"), ("マホ（ガルパン）", "Maho (GuP)")]:
            a.add(label, label)
            masked = a.prompt["lines"][label]["text"]
            self.assertEqual(a.finish(label, label, masked)["value"], en)
        self.assertFalse(a.prompt["speakers"])

    def test_scoped_addresses(self):
        a = Assignment()
        for i, (speaker, source, expected) in enumerate((
                (1095, "ショーグン！", "Shogun！"),
                (1125, "騎士さ！", "Kishi-sa！"),
                (1095, "ショーグン道中記", "ショーグン道中記"),
                (1125, "騎士さえ", "騎士さえ"),
                (None, "雪が\\n降る。暗黒騎士、騎士団", "雪が\\n降る。暗黒騎士、騎士団"),
                (None, "騎士きゅ～ん", "Kishi-kyun"))):
            a.add(i, source, speaker=speaker)
            result = a.finish(i, source, a.prompt["lines"][i]["text"])
            self.assertEqual(result["value"], expected)
            self.assertFalse(result["flags"])
        for i, speaker in enumerate((None, 1055), 10):
            a.add(i, "ショーグン", speaker=speaker)
            self.assertEqual(a.prompt["lines"][i]["unconfirmed"], ["Shogun"])
        a.add(12, "ショーグンと騎士", speaker=1095)
        self.assertEqual(a.prompt["lines"][12]["unconfirmed"], ["Kishi"])
        a.add(13, "雪遊びと雪", confirmed_mentions=[1027])
        self.assertEqual(a.finish(13, "雪遊びと雪", a.prompt["lines"][13]["text"])["value"], "雪遊びとYuki")

    def test_reviewed_common_words_are_local(self):
        a = Assignment(self.root)
        phrases = {
            "騎士": ["私の騎士になる日", "わたしだけの騎士です", "我が騎士よ。あなたが生まれた日",
                   "わたしの騎士だったら", "女海賊と騎士はその後", r"騎士の\n帰るべき居場所"],
            "雪": ["雪…こうして触れてみると"],
            "主人公": [r"ヒロインの名前がシオリで、\nしゅ、主人公の名前"],
            "こころ": ["こころの、かがやき", "こころがうさぎさんみたく"],
        }
        for word, examples in phrases.items():
            for phrase in examples:
                sub = a.engine.substitute(phrase)
                self.assertFalse(sub.unconfirmed, phrase)
                expected = ["シオリ"] if word == "主人公" else []
                self.assertEqual([item.matched_jp for item in sub.ledger], expected)
                self.assertTrue(a.engine.substitute(phrase + "。" + word).unconfirmed)
                active = a.engine.substitute(phrase, active_entity_ids={1026, 1027, 1029})
                self.assertEqual(active.ledger, sub.ledger)

    def test_uzuki_rin(self):
        a = Assignment(self.root)
        pair = r"リンちゃんミオちゃん\n二人に負けない"
        for i, text in enumerate((pair, r"私もリンちゃんみたいな\n必殺技")):
            a.add(i, text, speaker=1060)
            sub = a.original[i][3]
            self.assertEqual(sub.ledger[0].entity_id, 1191)
            result = a.finish(i, text, sub.masked_jp)
            self.assertIn("Rin-chan", result["value"])
            self.assertFalse(result["flags"])
        for i, (speaker, text) in enumerate(((None, pair), (1060, "リンちゃん"),
                                             (1060, pair + "。リンちゃん")), 2):
            a.add(i, text, speaker=speaker)
            self.assertEqual(a.prompt["lines"][i]["unconfirmed"], ["Rin"])
        a.add(5, pair, speaker=1060, confirmed_mentions=[1130])
        self.assertEqual(a.original[5][3].ledger[0].entity_id, 1130)

    def test_comment_sources(self):
        db = self.root.parent / "sources.db"
        self.update("units", lambda u: u.update(references={"102001": 1117}, exceptions={}))
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""
                CREATE TABLE unit_data(unit_id INTEGER PRIMARY KEY, unit_name TEXT, kana TEXT);
                CREATE TABLE unit_profile(unit_id INTEGER PRIMARY KEY, voice TEXT);
                CREATE TABLE unit_comments(unit_id, target_unit_id, id, use_type, voice_id);
                CREATE TABLE room_unit_comments(unit_id, id, trigger, voice_id, time, description);
                INSERT INTO unit_data VALUES (102001,'ミミ','みみ');
                INSERT INTO room_unit_comments VALUES (192101,3933,2,1,0,'ちぇるーん☆');
            """)
            for uid, slots in [(102001,[1,2,3,4,5,11]), (102031,[6,7,8,9,10,12]), (102061,[13,14,15,16,17])]:
                conn.executemany("INSERT INTO unit_comments VALUES (?,0,?,?,?)",
                                 [(uid, 1020000 + k, 2 if v == 6 else 1, v) for v, k in enumerate(slots, 1)])
            for offset in (0, 1):
                conn.executemany("INSERT INTO room_unit_comments VALUES (?,?,1,?,0,?)",
                                 [(102001 + offset, i + 25 * offset, i, str(i)) for i in range(24)])
            conn.commit()
            snap = resolve(db, self.root)
            self.assertEqual(snap["comment_sources"], {"102031": 1117, "102061": 1117,
                                                       "102002": 1117, "192101": 1193})
            self.assertNotIn("102031", snap["units"])
            worker = Assignment(self.root, snap)
            worker.add(1, "ちぇるーん☆", unit=192101)
            self.assertEqual(worker.prompt["lines"][1]["speaker"], 1193)
            conn.executescript("""
                UPDATE unit_comments SET use_type=3 WHERE id=1020001;
                UPDATE room_unit_comments SET description='different' WHERE unit_id!=102001;
            """)
            self.assertEqual(resolve(db, self.root)["unresolved_sources"],
                             ["102002", "102031", "102061", "192101"])

    def test_group_cards(self):
        db = self.root.parent / "comments.db"
        refs = {"180801": 1144, "102001": 1117, "100401": 1112, "103601": 1003}
        self.update("units", lambda u: u.update(references=refs, exceptions={}))
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""
                CREATE TABLE unit_data(unit_id INTEGER PRIMARY KEY, unit_name TEXT, kana TEXT);
                CREATE TABLE unit_profile(unit_id INTEGER PRIMARY KEY, voice TEXT);
                CREATE TABLE unit_comments(unit_id INTEGER, target_unit_id INTEGER);
                CREATE TABLE room_unit_comments(unit_id INTEGER);
                INSERT INTO unit_data VALUES (180801,'ミソギ＆ミミ＆キョウカ','');
            """)
            for uid, card, target, name, kana in [
                    (102001,120401,120402,"ミミ","みみ"),
                    (100401,120501,120501,"ミソギ","みそぎ"),
                    (103601,120601,120602,"キョウカ","きょうか")]:
                conn.executemany("INSERT INTO unit_data VALUES (?,?,?)",
                                 [(uid,name,kana),(card,name+"（リトルリリカル）",kana)])
                conn.execute("INSERT INTO room_unit_comments VALUES (?)", (card,))
                conn.executemany("INSERT INTO unit_comments VALUES (?,?)",
                                 [(180801,target),(180831,target)])
            conn.execute("INSERT INTO unit_comments VALUES (999999,120402)")
            conn.commit()
            snapshot = resolve(db, self.root)
            self.assertFalse(snapshot["unresolved_dialogue"])
            self.assertFalse(snapshot["unresolved_targets"])
            self.assertEqual(snapshot["units"]["120401"]["owner"], 1117)
            self.assertEqual(snapshot["comment_members"]["180831"]["120602"], 1003)
            self.assertNotIn("999999", snapshot["comment_members"])
            conn.execute("UPDATE unit_data SET kana='other' WHERE unit_id=120401")
            conn.commit()
            snapshot = resolve(db, self.root)
            self.assertIn("120401", snapshot["unresolved_dialogue"])
            self.assertIn(["180801","120402"], snapshot["unresolved_targets"])
            self.assertNotIn("180831", snapshot["comment_members"])

    def test_db(self):
        db = self.root.parent / "db #1.db"
        refs = {"100901": 1055}
        self.update("units", lambda u: u.update(references=refs, exceptions={}))
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""
                CREATE TABLE unit_data(unit_id INTEGER PRIMARY KEY, unit_name TEXT, kana TEXT);
                CREATE TABLE unit_profile(unit_id INTEGER PRIMARY KEY, voice TEXT);
            """)
            for uid, suffix, actor in [
                (100901, "", "Actor"), (113201, "（サマー）", "Actor"),
                (999901, "（新衣装）", "Actor"), (999902, "（新衣装）", "Actor"),
                (999903, "（新衣装）", "？？"), (999904, "（新衣装）", None),
                (999905, "（新衣装）", "Other"), (999906, "", "Actor")]:
                conn.execute("INSERT INTO unit_data VALUES (?,?,?)", (uid, "アンナ" + suffix, "あんな"))
                conn.execute("INSERT INTO unit_profile VALUES (?,?)", (uid, actor))
            conn.commit()
        before = {p: p.read_bytes() for p in self.root.glob("*.json")}
        snapshot = resolve(db, self.root)
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.assertEqual(snapshot["units"]["113201"]["display"], "Anna (Summer)")
        self.assertEqual(snapshot["unknown_suffixes"]["新衣装"][:2], ["999901", "999902"])
        self.assertIsNone(snapshot["units"]["999901"]["display"])
        for uid in range(999903, 999907):
            self.assertIsNone(snapshot["units"][str(uid)]["owner"])
        a = Assignment(self.root, snapshot)
        for i in range(3):
            a.add(i, "こんにちは", unit=999901)
            a.add(i + 10, "こんにちは", unit=999903)
        self.assertEqual(set(a.prompt["speakers"]), {1055})
        self.assertEqual(len(a.gaps), 1)
        self.update("variants", lambda rows: rows.append(dict(rows[0], id=5999, jp="新衣装", en="New")))
        approved = resolve(db, self.root)
        self.assertEqual(approved["units"]["999901"]["display"], "Anna (New)")
        self.assertIn("999901", changes(snapshot, approved))
        self.update("units", lambda u: u["exceptions"].update({
            "999901": {"entry_id": 1055, "owner": None, "display_en": "Explicit"}}))
        self.assertIsNone(resolve(db, self.root)["units"]["999901"]["owner"])
        self.update("characters", lambda rows: rows.append(dict(
            next(r for r in rows if r["id"] == 1055), id=1998)))
        self.assertIsNone(resolve(db, self.root)["units"]["113201"]["owner"])

    def test_malformed_suffixes(self):
        for name in ("アンナ（ ）", "アンナ()", "アンナ（夏)", "アンナ(夏)（冬）"):
            self.assertEqual(parts(name), (None, None))
