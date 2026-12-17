#!/usr/bin/env python3
"""Regression & unit tests for tools/glossary/glossary_placeholder.py."""

from __future__ import annotations

import unittest

from glossary_placeholder import GlossaryPlaceholderEngine


class GlossaryPlaceholderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = GlossaryPlaceholderEngine.from_file()
        cls.by_jp = {e["jp"]: e for e in cls.engine.active_entries}

    def test_raw_jp_sentinel_is_hard_error(self) -> None:
        with self.assertRaises(ValueError):
            self.engine.substitute("これは[[G_F_1001]]を含む不正な入力")

    def test_prompt_only_character_unmasked_tracking_respects_context_and_avoid(self) -> None:
        entry = {
            "id": 9001,
            "category": "character",
            "jp": "試験花子",
            "en": "Test Hanako",
            "mode": "prompt_only",
            "contexts": ["ui"],
            "enforce": "warning",
            "avoid": ["Hanako"],
        }
        engine = GlossaryPlaceholderEngine(
            {"schema_version": 3, "entries": [entry], "honorifics": {}}
        )

        ui_res = engine.substitute("試験花子が来た", context="ui")
        self.assertEqual(ui_res.masked_jp, "試験花子が来た")
        self.assertEqual(ui_res.active_unmasked_terms[0]["id"], "9001")
        report = engine.verify_and_restore(
            "Hanako arrived.",
            ui_res.ledger,
            context="ui",
            active_unmasked_terms=ui_res.active_unmasked_terms,
        )
        self.assertEqual(report.status, "soft_flag")
        self.assertEqual(
            report.avoid_warnings,
            ["Found forbidden 'Hanako' for '試験花子' (expected 'Test Hanako')"],
        )

        dialogue_res = engine.substitute("試験花子が来た", context="dialogue")
        self.assertEqual(dialogue_res.active_unmasked_terms, [])
        dialogue_report = engine.verify_and_restore(
            "Hanako arrived.",
            dialogue_res.ledger,
            context="dialogue",
            active_unmasked_terms=dialogue_res.active_unmasked_terms,
        )
        self.assertEqual(dialogue_report.status, "pass")
        self.assertEqual(dialogue_report.avoid_warnings, [])

    def test_invalid_context_raises_value_error(self) -> None:
        for bad_ctx in ("battle", "story", "", "unknown"):
            with self.subTest(context=bad_ctx):
                with self.assertRaises(ValueError):
                    self.engine.substitute("キャルが来た", context=bad_ctx)
                with self.assertRaises(ValueError):
                    self.engine.verify_and_restore("Kyaru arrived.", [], context=bad_ctx)

    def test_honorific_slot_and_lexeme_excludes(self) -> None:
        # ユイちゃんと食べて -> slotted :chan + と食べて
        res = self.engine.substitute("ユイちゃんと食べて")
        yui_id = self.by_jp["ユイ"]["id"]
        self.assertEqual(res.masked_jp, f"[[G_F_{yui_id:04d}:chan]]と食べて")

        # Duplicate trailing honorific dedup on restore
        rep = self.engine.verify_and_restore(
            f"Eat with [[G_F_{yui_id:04d}:chan]]-chan!", res.ledger
        )
        self.assertEqual(rep.status, "pass")
        self.assertEqual(rep.restored_en, "Eat with Yui-chan!")

        # Removed false-blocking excludes: さんから & ちゃんこそ MUST attach slots
        jun_res = self.engine.substitute("ジュンさんから預かった")
        jun_id = self.by_jp["ジュン"]["id"]
        self.assertEqual(jun_res.masked_jp, f"[[G_F_{jun_id:04d}:san]]から預かった")

        shiori_res = self.engine.substitute("シオリちゃんこそ元気？")
        shiori_id = self.by_jp["シオリ"]["id"]
        self.assertEqual(shiori_res.masked_jp, f"[[G_F_{shiori_id:04d}:chan]]こそ元気？")

        # Locked lexeme exclude MUST block slot attachment
        chanko_res = self.engine.substitute("キャルちゃんこ鍋を食べる")
        kyaru_id = self.by_jp["キャル"]["id"]
        self.assertEqual(chanko_res.masked_jp, f"[[G_F_{kyaru_id:04d}]]ちゃんこ鍋を食べる")

        # Pruned :kyun must NOT attach as a productive slot
        kyun_res = self.engine.substitute("キャルきゅん")
        self.assertEqual(kyun_res.masked_jp, f"[[G_F_{kyaru_id:04d}]]きゅん")

    def test_elongated_honorifics_and_pr91_compound_precedence(self) -> None:
        # Elongated honorifics remain un-slotted outside the token
        kyaru_id = self.by_jp["キャル"]["id"]
        res_el = self.engine.substitute("キャルちゃーん、待って！")
        self.assertEqual(res_el.masked_jp, f"[[G_F_{kyaru_id:04d}]]ちゃーん、待って！")

        kariza_id = self.by_jp["カリザ"]["id"]
        res_kyun = self.engine.substitute("カリザきゅ～ん♪")
        self.assertEqual(res_kyun.masked_jp, f"[[G_M_{kariza_id:04d}]]きゅ～ん♪")

        # PR #91 explicit compounds match atomically via longest-match precedence
        kds_id = self.by_jp["騎士殿さん"]["id"]
        res_kds = self.engine.substitute("騎士殿さ～ん、お帰りなさい！")
        self.assertEqual(res_kds.masked_jp, f"[[G_M_{kds_id:04d}]]、お帰りなさい！")
        self.assertIsNone(res_kds.ledger[0].slot)

        peco_san_id = self.by_jp["ペコさん"]["id"]
        res_ps = self.engine.substitute("ペコさん、ありがとう！")
        self.assertEqual(res_ps.masked_jp, f"[[G_F_{peco_san_id:04d}]]、ありがとう！")

    def test_shadow_newline_excludes_and_separate_line_katakana_names(self) -> None:
        # Mid-word \\n wrapped compounds are suppressed via \\n-normalized shadow view
        res_ub = self.engine.substitute("スキルやユニ\\nオンバーストを使う")
        self.assertEqual(res_ub.masked_jp, "スキルやユニ\\nオンバーストを使う")
        self.assertEqual(res_ub.ledger, [])

        res_tomo = self.engine.substitute("ひとりぼっちのためのトモ\\nダチ行進曲")
        self.assertEqual(res_tomo.masked_jp, "ひとりぼっちのためのトモ\\nダチ行進曲")
        self.assertEqual(res_tomo.ledger, [])

        # Legitimate separate-line katakana names MUST NOT be falsely blocked
        riri_id = self.by_jp["リリ"]["id"]
        res_riri = self.engine.substitute("大丈夫ですよー\\nリリちゃんも一緒に行こう！")
        self.assertEqual(
            res_riri.masked_jp,
            f"大丈夫ですよー\\n[[G_F_{riri_id:04d}:chan]]も一緒に行こう！",
        )

        kyaru_id = self.by_jp["キャル"]["id"]
        kokkoro_id = self.by_jp["コッコロ"]["id"]
        res_two = self.engine.substitute("キャル\\nコッコロ")
        self.assertEqual(
            res_two.masked_jp,
            f"[[G_F_{kyaru_id:04d}]]\\n[[G_F_{kokkoro_id:04d}]]",
        )

    def test_loanword_excludes_and_katakana_boundaries(self) -> None:
        for clean_jp in (
            "サテュレイト・レイ！",
            "アン・ドゥ・トロワ♪",
            "ロー・アン・グル！",
            "リーグ・アンのトップチーム",
            "プリンセスとグレイスとヴァイオレット",
        ):
            res = self.engine.substitute(clean_jp)
            # Only グレイス and ヴァイオレット should match; never レイ/アン/イオ/リン
            matched_jps = {item.matched_jp for item in res.ledger}
            self.assertTrue(matched_jps.isdisjoint({"レイ", "アン", "イオ", "リン"}), clean_jp)

    def test_stutter_guards_katakana_and_kishi_only(self) -> None:
        # Katakana stutter skipped
        res_k = self.engine.substitute("キ、キャル！？")
        self.assertEqual(res_k.masked_jp, "キ、キャル！？")
        self.assertEqual(len(res_k.stutter_skips), 1)

        # Targeted kanji stutter き、騎士 skipped
        res_kishi = self.engine.substitute("き、騎士さん、起きてください……！")
        self.assertEqual(res_kishi.masked_jp, "き、騎士さん、起きてください……！")
        self.assertEqual(len(res_kishi.stutter_skips), 1)

        # Interjection あ、主さま MUST remain masked!
        aruji_id = self.by_jp["主さま"]["id"]
        res_aruji = self.engine.substitute("あ、主さま！？")
        self.assertEqual(res_aruji.masked_jp, f"あ、[[G_M_{aruji_id:04d}]]！？")

    def test_order_independent_alias_tokens(self) -> None:
        kuuka_id = self.by_jp["クウカ"]["id"]
        full_id = self.by_jp["遠見空花"]["id"]
        # Same-en alias 空花 collapses to canonical ID; distinct-en 遠見空花 emits own ID
        res = self.engine.substitute("空花の本名は遠見空花です。")
        self.assertEqual(
            res.masked_jp,
            f"[[G_F_{kuuka_id:04d}]]の本名は[[G_F_{full_id:04d}]]です。",
        )
        # Reordered English clauses restore identically and unambiguously
        rep = self.engine.verify_and_restore(
            f"[[G_F_{full_id:04d}]] is the real name of [[G_F_{kuuka_id:04d}]].",
            res.ledger,
        )
        self.assertEqual(rep.status, "pass")
        self.assertEqual(rep.restored_en, "Kuuka Tomi is the real name of Kuuka.")

    def test_male_locks_and_context_gated_yuki_kanji(self) -> None:
        kaiser_id = self.by_jp["カイザーインサイト"]["id"]
        mana_id = self.by_jp["千里真那"]["id"]
        res_k = self.engine.substitute("覇瞳皇帝の正体は千里真那だ。")
        self.assertEqual(
            res_k.masked_jp,
            f"[[G_M_{kaiser_id:04d}]]の正体は[[G_M_{mana_id:04d}]]だ。",
        )

        # Bare 雪 is context_gated (untouched without active_entity_ids)
        res_snow = self.engine.substitute("雪が降ってきた。")
        self.assertEqual(res_snow.masked_jp, "雪が降ってきた。")
        # When Yuki entity is active, 雪 collapses to Yuki's canonical M token
        yuki_id = self.by_jp["ユキ"]["id"]
        res_yuki_rw = self.engine.substitute("雪、こっちだよ！", active_entity_ids={yuki_id})
        self.assertEqual(res_yuki_rw.masked_jp, f"[[G_M_{yuki_id:04d}]]、こっちだよ！")

    def test_context_aware_integrity_gate(self) -> None:
        kyaru_id = self.by_jp["キャル"]["id"]
        kuuka_id = self.by_jp["クウカ"]["id"]
        mimi_id = self.by_jp["ミミ"]["id"]
        duo_id = self.by_jp["アキノ＆サレン"]["id"]
        akino_id = self.by_jp["アキノ"]["id"]

        # 1. Hard-reject unknown ID, mutated tag, bracket-stripped leak, and UI output==0
        res1 = self.engine.substitute("キャルが笑った。")
        self.assertEqual(
            self.engine.verify_and_restore("[[G_F_9999]] laughed.", res1.ledger).status,
            "hard_reject",
        )
        self.assertEqual(
            self.engine.verify_and_restore(f"[[G_M_{kyaru_id:04d}]] laughed.", res1.ledger).status,
            "hard_reject",
        )
        self.assertEqual(
            self.engine.verify_and_restore(f"G_F_{kyaru_id:04d} laughed.", res1.ledger).status,
            "hard_reject",
        )
        self.assertEqual(
            self.engine.verify_and_restore("She laughed.", res1.ledger, context="ui").status,
            "hard_reject",
        )

        # 2. Auto-allow repeat pronominalization (>=2 -> >=1)
        res_rep = self.engine.substitute("キャルはキャルの杖を持った。")
        rep_ok = self.engine.verify_and_restore(
            f"[[G_F_{kyaru_id:04d}]] held her staff.", res_rep.ledger
        )
        self.assertEqual(rep_ok.status, "pass")

        # 3. Self-reference styles: first_person (auto-allow), third_person_name (soft_flag), mixed (deterministic)
        self.assertEqual(
            self.engine.verify_and_restore("I laughed.", res1.ledger, speaker_id=kyaru_id).status,
            "pass",
        )
        res_kuuka = self.engine.substitute("クウカは嬉しいです！")
        self.assertEqual(
            self.engine.verify_and_restore("I am happy!", res_kuuka.ledger, speaker_id=kuuka_id).status,
            "soft_flag",
        )
        res_mimi = self.engine.substitute("ミミも手伝うよ！")
        self.assertEqual(
            self.engine.verify_and_restore("I'll help too!", res_mimi.ledger, speaker_id=mimi_id).status,
            "pass",
        )
        self.assertEqual(
            self.engine.verify_and_restore("Helping too!", res_mimi.ledger, speaker_id=mimi_id).status,
            "soft_flag",
        )

        # 4. Duo/trio 'we' elision when speaker_id in members
        res_duo = self.engine.substitute("アキノ＆サレンにお任せを！")
        self.assertEqual(
            self.engine.verify_and_restore("Leave it to us!", res_duo.ledger, speaker_id=akino_id).status,
            "pass",
        )
        self.assertEqual(
            self.engine.verify_and_restore("Leave it to them!", res_duo.ledger, speaker_id=kyaru_id).status,
            "soft_flag",
        )
        self.assertEqual(res_duo.ledger[0].tag, "PL")
        self.assertEqual(res_duo.ledger[0].token_id, duo_id)

    def test_ngui_tags_protection_and_base_text_masking(self) -> None:
        kyaru_id = self.by_jp["キャル"]["id"]
        yui_id = self.by_jp["ユイ"]["id"]

        # Short katakana inside [rub:...] ruby annotation MUST NOT be masked
        res_ray = self.engine.substitute("[rub:レイ]光線[/rub]を放つ！")
        self.assertEqual(res_ray.masked_jp, "[rub:レイ]光線[/rub]を放つ！")
        self.assertEqual(res_ray.ledger, [])

        res_an = self.engine.substitute("[rub:アン]計画[/rub]を実行する")
        self.assertEqual(res_an.masked_jp, "[rub:アン]計画[/rub]を実行する")
        self.assertEqual(res_an.ledger, [])

        # Ruby annotations may span physical lines; protect the full opening tag while masking its base text.
        res_multiline_ray = self.engine.substitute("[rub:レイ\n光線]光線[/rub]")
        self.assertEqual(res_multiline_ray.masked_jp, "[rub:レイ\n光線]光線[/rub]")
        self.assertEqual(res_multiline_ray.ledger, [])

        res_multiline_base = self.engine.substitute("[rub:・\n・]キャル[/rub]")
        self.assertEqual(res_multiline_base.masked_jp, f"[rub:・\n・][[G_F_{kyaru_id:04d}]][/rub]")

        res_empty_ruby = self.engine.substitute("[rub:]キャル[/rub]")
        self.assertEqual(res_empty_ruby.masked_jp, f"[rub:][[G_F_{kyaru_id:04d}]][/rub]")

        # Base text inside [rub:・]...[/rub] and adjacent to NGUI formatting/gradient tags MUST mask
        res_rub_base = self.engine.substitute("[rub:・]キャル[/rub]が来た")
        self.assertEqual(res_rub_base.masked_jp, f"[rub:・][[G_F_{kyaru_id:04d}]][/rub]が来た")

        res_bold = self.engine.substitute("[b]キャル[/b]と[i]ユイ[/i]")
        self.assertEqual(
            res_bold.masked_jp,
            f"[b][[G_F_{kyaru_id:04d}]][/b]と[i][[G_F_{yui_id:04d}]][/i]",
        )

        res_fmt = self.engine.substitute("[u][s][sub][sup][c]キャル[/c][/sup][/sub][/s][/u]")
        self.assertEqual(
            res_fmt.masked_jp,
            f"[u][s][sub][sup][c][[G_F_{kyaru_id:04d}]][/c][/sup][/sub][/s][/u]",
        )

        res_grad = self.engine.substitute("[FF0000-00FF00]キャル[-]と[112233,445566]ユイ[-]")
        self.assertEqual(
            res_grad.masked_jp,
            f"[FF0000-00FF00][[G_F_{kyaru_id:04d}]][-]と[112233,445566][[G_F_{yui_id:04d}]][-]",
        )

        # Arbitrary [Word] brackets are NOT protected as NGUI tags
        res_arb = self.engine.substitute("[キャル]のメモ")
        self.assertEqual(res_arb.masked_jp, f"[[[G_F_{kyaru_id:04d}]]]のメモ")

    def test_real_newline_portability_in_substitute_and_restore(self) -> None:
        riri_id = self.by_jp["リリ"]["id"]
        kyaru_id = self.by_jp["キャル"]["id"]
        kokkoro_id = self.by_jp["コッコロ"]["id"]
        mimi_id = self.by_jp["ミミ"]["id"]

        # Mid-word real \n and \r\n wraps are suppressed via shadow jp_exclude
        res_ub_lf = self.engine.substitute("スキルやユニ\nオンバーストを使う")
        self.assertEqual(res_ub_lf.masked_jp, "スキルやユニ\nオンバーストを使う")
        self.assertEqual(res_ub_lf.ledger, [])

        res_tomo_crlf = self.engine.substitute("ひとりぼっちのためのトモ\r\nダチ行進曲")
        self.assertEqual(res_tomo_crlf.masked_jp, "ひとりぼっちのためのトモ\r\nダチ行進曲")
        self.assertEqual(res_tomo_crlf.ledger, [])

        # Separate-line names with real \n MUST NOT trigger katakana stutter skips or shadow excludes
        res_marie = self.engine.substitute("マリー\nリリちゃん")
        self.assertEqual(res_marie.masked_jp, f"マリー\n[[G_F_{riri_id:04d}:chan]]")
        self.assertEqual(res_marie.stutter_skips, [])

        res_pair = self.engine.substitute("キャル\nコッコロ")
        self.assertEqual(
            res_pair.masked_jp,
            f"[[G_F_{kyaru_id:04d}]]\n[[G_F_{kokkoro_id:04d}]]",
        )
        self.assertEqual(res_pair.stutter_skips, [])

        # verify_and_restore preserves real \n / \r\n wraps and handles mixed self_ref_style across lines
        rep_pair = self.engine.verify_and_restore(
            f"[[G_F_{kyaru_id:04d}]]\r\n[[G_F_{kokkoro_id:04d}]]",
            res_pair.ledger,
        )
        self.assertEqual(rep_pair.status, "pass")
        self.assertEqual(rep_pair.restored_en, "Kyaru\r\nKokkoro")

        res_mimi = self.engine.substitute("ミミも手伝うよ！")
        rep_mimi_lf = self.engine.verify_and_restore(
            "Sure!\nI'll help too!",
            res_mimi.ledger,
            speaker_id=mimi_id,
        )
        self.assertEqual(rep_mimi_lf.status, "pass")
        self.assertEqual(rep_mimi_lf.restored_en, "Sure!\nI'll help too!")

        rep_mimi_crlf = self.engine.verify_and_restore(
            "Okay!\r\nLet me help too!",
            res_mimi.ledger,
            speaker_id=mimi_id,
        )
        self.assertEqual(rep_mimi_crlf.status, "pass")
        self.assertEqual(rep_mimi_crlf.restored_en, "Okay!\r\nLet me help too!")

        rep_mimi_drop = self.engine.verify_and_restore(
            "Okay!\nHelping too!",
            res_mimi.ledger,
            speaker_id=mimi_id,
        )
        self.assertEqual(rep_mimi_drop.status, "soft_flag")

    def test_avoid_severity_gates_and_ledger_and_stutter_audit(self) -> None:
        kyaru_id = self.by_jp["キャル"]["id"]

        # 1. forbidden_rhs_patterns -> hard_reject (restored_en is None)
        res_ok = self.engine.substitute("キャルが来た")
        rep_rhs = self.engine.verify_and_restore(
            f"[[G_F_{kyaru_id:04d}]] came. TL Note: test",
            res_ok.ledger,
        )
        self.assertEqual(rep_rhs.status, "hard_reject")
        self.assertIsNone(rep_rhs.restored_en)
        self.assertTrue(any("TL_NOTE_LEAK" in e for e in rep_rhs.hard_errors))

        # 2. enforce == "error" on ledger entry (including 1st-person elision) -> hard_reject
        rep_elided = self.engine.verify_and_restore(
            "I'm Karyl!",
            res_ok.ledger,
            speaker_id=kyaru_id,
        )
        self.assertEqual(rep_elided.status, "hard_reject")
        self.assertIsNone(rep_elided.restored_en)

        # 3. enforce == "error" on stutter_skips (via active_unmasked_terms OR stutter_skips arg)
        res_stutter = self.engine.substitute("キ、キャル！？")
        rep_stutter_auto = self.engine.verify_and_restore(
            "K-Karyl!?",
            res_stutter.ledger,
            active_unmasked_terms=res_stutter.active_unmasked_terms,
        )
        self.assertEqual(rep_stutter_auto.status, "hard_reject")
        self.assertIsNone(rep_stutter_auto.restored_en)

        rep_stutter_arg = self.engine.verify_and_restore(
            "K-Karyl!?",
            res_stutter.ledger,
            stutter_skips=res_stutter.stutter_skips,
        )
        self.assertEqual(rep_stutter_arg.status, "hard_reject")
        self.assertIsNone(rep_stutter_arg.restored_en)

        # 4. enforce levels: error / warning / advisory / none
        for level, expected_status, expect_restored, expect_warn in (
            ("error", "hard_reject", False, False),
            ("warning", "soft_flag", True, True),
            ("advisory", "pass", True, True),
            ("none", "pass", True, False),
        ):
            with self.subTest(enforce=level):
                eng = GlossaryPlaceholderEngine(
                    {
                        "schema_version": 3,
                        "entries": [
                            {
                                "id": 9101,
                                "category": "term",
                                "jp": "試験語",
                                "en": "Test Term",
                                "mode": "prompt_only",
                                "enforce": level,
                                "avoid": ["BadTerm"],
                            }
                        ],
                        "honorifics": {},
                    }
                )
                sub = eng.substitute("試験語です")
                rep = eng.verify_and_restore(
                    "This is BadTerm.",
                    sub.ledger,
                    active_unmasked_terms=sub.active_unmasked_terms,
                )
                self.assertEqual(rep.status, expected_status)
                if expect_restored:
                    self.assertEqual(rep.restored_en, "This is BadTerm.")
                else:
                    self.assertIsNone(rep.restored_en)
                self.assertEqual(bool(rep.avoid_warnings), expect_warn)

        # 5. Distinct-en alias (斜 -> Nana) must not collide with canonical avoid (ナーナ avoid: ["Nana"])
        naana_id = self.by_jp["ナーナ"]["id"]
        sub_nana = self.engine.substitute("斜が来た", active_entity_ids={naana_id})
        rep_nana = self.engine.verify_and_restore(
            f"{sub_nana.ledger[0].token} came.",
            sub_nana.ledger,
        )
        self.assertEqual(rep_nana.status, "pass")
        self.assertEqual(rep_nana.restored_en, "Nana came.")

        # 6. Case-only avoid (リマリマ -> Lima-lima, avoid: ["Lima-Lima"]) allows canonical casing
        sub_limalima = self.engine.substitute("リマリマだよ")
        rep_limalima_ok = self.engine.verify_and_restore(
            f"It's {sub_limalima.ledger[0].token}!",
            sub_limalima.ledger,
        )
        self.assertEqual(rep_limalima_ok.status, "pass")
        self.assertEqual(rep_limalima_ok.restored_en, "It's Lima-lima!")
        rep_limalima_bad = self.engine.verify_and_restore(
            "It's Lima-Lima!",
            sub_limalima.ledger,
        )
        self.assertEqual(rep_limalima_bad.status, "hard_reject")

    def test_restore_uses_frozen_ledger_snapshot(self) -> None:
        import copy

        data = copy.deepcopy(self.engine.data)
        eng = GlossaryPlaceholderEngine(data)
        yui_id = self.by_jp["ユイ"]["id"]
        sub = eng.substitute("ユイちゃん！")
        eng.entries_by_id[yui_id]["en"] = "MUTATED"
        eng.slot_to_en["chan"] = "-mutated"

        rep = eng.verify_and_restore(f"[[G_F_{yui_id:04d}:chan]]!", sub.ledger)
        self.assertEqual(rep.status, "pass")
        self.assertEqual(rep.restored_en, "Yui-chan!")

    def test_case_insensitive_first_person_protected_spans_and_lowercase_leaks(self) -> None:
        mimi_id = self.by_jp["ミミ"]["id"]
        res_mimi = self.engine.substitute("ミミも手伝うよ！")
        for en_out in ("My turn to help!", "We can do it!", "Our best shot!"):
            with self.subTest(en_out=en_out):
                rep = self.engine.verify_and_restore(
                    en_out, res_mimi.ledger, speaker_id=mimi_id
                )
                self.assertEqual(rep.status, "pass")

        kyaru_id = self.by_jp["キャル"]["id"]
        # Uppercase ruby, size, url, NGUI reset [/], uppercase XML color tag
        self.assertEqual(self.engine.substitute("[RUB:レイ]光線[/RUB]").ledger, [])
        self.assertEqual(
            self.engine.substitute("[SIZE=24]キャル[/SIZE][/]").masked_jp,
            f"[SIZE=24][[G_F_{kyaru_id:04d}]][/SIZE][/]",
        )
        self.assertEqual(
            self.engine.substitute("[URL=https://example.com/キャル]キャル[/URL]").masked_jp,
            f"[URL=https://example.com/キャル][[G_F_{kyaru_id:04d}]][/URL]",
        )
        self.assertEqual(
            self.engine.substitute("<COLOR%3D#FF0000>キャル</COLOR>").masked_jp,
            f"<COLOR%3D#FF0000>[[G_F_{kyaru_id:04d}]]</COLOR>",
        )

        # Lowercase leaks must be hard-rejected
        res_kyaru = self.engine.substitute("キャルが笑った。")
        for leaked in (
            f"[[g_f_{kyaru_id:04d}]] laughed.",
            "[[g_f_1001 broken",
            f"g_f_{kyaru_id:04d} laughed.",
            f"g_f_{kyaru_id:04d}:chan laughed.",
        ):
            with self.subTest(leaked=leaked):
                self.assertEqual(
                    self.engine.verify_and_restore(leaked, res_kyaru.ledger).status,
                    "hard_reject",
                )

    def test_newline_normalized_avoid_and_forbidden_rhs_and_standalone_cr(self) -> None:
        kyaru_id = self.by_jp["キャル"]["id"]
        res_k = self.engine.substitute("キャルが来た")

        # Literal \\n and standalone \r before avoid / forbidden_rhs must still hard_reject
        for bad_en in ("Hi!\\nKaryl", "Hi!\rKaryl", "Great!\\nTL Note: foo", "Great!\rTL Note: foo"):
            with self.subTest(bad_en=bad_en):
                rep = self.engine.verify_and_restore(bad_en, res_k.ledger, speaker_id=kyaru_id)
                self.assertEqual(rep.status, "hard_reject")
                self.assertIsNone(rep.restored_en)

        # Multi-word avoid wrapped across \n / \\n / \r
        eng = GlossaryPlaceholderEngine(
            {
                "schema_version": 3,
                "entries": [
                    {
                        "id": 9201,
                        "category": "term",
                        "jp": "試験複合語",
                        "en": "Test Compound",
                        "mode": "prompt_only",
                        "enforce": "error",
                        "avoid": ["bad phrase"],
                    }
                ],
                "honorifics": {},
            }
        )
        sub_mw = eng.substitute("試験複合語です")
        for wrapped in ("It is a bad\nphrase.", "It is a bad\\nphrase.", "It is a bad\rphrase."):
            with self.subTest(wrapped=wrapped):
                rep_mw = eng.verify_and_restore(
                    wrapped,
                    sub_mw.ledger,
                    active_unmasked_terms=sub_mw.active_unmasked_terms,
                )
                self.assertEqual(rep_mw.status, "hard_reject")
                self.assertIsNone(rep_mw.restored_en)

        # Standalone \r shadow view jp_exclude, real \r separation, and norm_en mixed self_ref
        self.assertEqual(
            self.engine.substitute("スキルやユニ\rオンバーストを使う").ledger,
            [],
        )
        kokkoro_id = self.by_jp["コッコロ"]["id"]
        res_pair_cr = self.engine.substitute("キャル\rコッコロ")
        self.assertEqual(
            res_pair_cr.masked_jp,
            f"[[G_F_{kyaru_id:04d}]]\r[[G_F_{kokkoro_id:04d}]]",
        )
        mimi_id = self.by_jp["ミミ"]["id"]
        res_mimi = self.engine.substitute("ミミも手伝うよ！")
        rep_mimi_cr = self.engine.verify_and_restore(
            "Okay!\rI'll help too!",
            res_mimi.ledger,
            speaker_id=mimi_id,
        )
        self.assertEqual(rep_mimi_cr.status, "pass")
        self.assertEqual(rep_mimi_cr.restored_en, "Okay!\rI'll help too!")

    def test_clean_1_to_1_restore_skips_avoid_while_drops_are_audited(self) -> None:
        quria_id = self.by_jp["クリア"]["id"]
        kyaru_id = self.by_jp["キャル"]["id"]

        # Clean 1:1 restore MUST NOT false-flag prose words overlapping entry's avoid list
        sub_q = self.engine.substitute("クリアが空を見上げた。", active_entity_ids={quria_id})
        rep_q = self.engine.verify_and_restore(
            f"[[G_F_{quria_id:04d}]] looked up at the clear sky.",
            sub_q.ledger,
        )
        self.assertEqual(rep_q.status, "pass")
        self.assertEqual(rep_q.restored_en, "Quria looked up at the clear sky.")

        # 2 -> 1 repeat pronominalization drop MUST still audit avoid and hard_reject on leak
        sub_rep = self.engine.substitute("キャルはキャルの杖を持った。")
        rep_drop_avoid = self.engine.verify_and_restore(
            f"[[G_F_{kyaru_id:04d}]] held Karyl's staff.",
            sub_rep.ledger,
        )
        self.assertEqual(rep_drop_avoid.status, "hard_reject")
        self.assertIsNone(rep_drop_avoid.restored_en)

        # 1 -> 0 elision MUST still audit avoid and hard_reject on leak
        sub_one = self.engine.substitute("キャルが来た。")
        rep_elide_avoid = self.engine.verify_and_restore(
            "I'm Karyl!",
            sub_one.ledger,
            speaker_id=kyaru_id,
        )
        self.assertEqual(rep_elide_avoid.status, "hard_reject")
        self.assertIsNone(rep_elide_avoid.restored_en)

    def test_post_overlap_stutter_skips_suppress_losing_subspans(self) -> None:
        eng = GlossaryPlaceholderEngine(
            {
                "schema_version": 3,
                "entries": [
                    {
                        "id": 9301,
                        "category": "character",
                        "jp": "キャル",
                        "en": "Kyaru",
                        "gender": "F",
                        "pronoun": "she",
                        "gender_status": "verified",
                        "mode": "auto",
                    },
                    {
                        "id": 9302,
                        "category": "nickname",
                        "jp": "キャル・ザ・キャット",
                        "en": "Kyaru the Cat",
                        "gender": "F",
                        "pronoun": "she",
                        "gender_status": "verified",
                        "mode": "auto",
                    },
                    {
                        "id": 9303,
                        "category": "nickname",
                        "jp": "アキ、キャル",
                        "en": "Aki and Kyaru",
                        "gender": "PL",
                        "pronoun": "they",
                        "number": "plural",
                        "gender_status": "verified",
                        "mode": "auto",
                        "boundary_override": "none",
                    },
                ],
                "honorifics": {},
            }
        )

        # Winning stuttered compound must not leak losing base span into stutter_skips / active_unmasked
        res_comp = eng.substitute("キ、キャル・ザ・キャット！")
        self.assertEqual(res_comp.masked_jp, "キ、キャル・ザ・キャット！")
        self.assertEqual(res_comp.ledger, [])
        self.assertEqual([s for _, s in res_comp.stutter_skips], ["キャル・ザ・キャット"])
        self.assertEqual([t["id"] for t in res_comp.active_unmasked_terms], ["9302"])

        # Winning non-stuttered longer span must suppress inner stuttered sub-span
        res_outer = eng.substitute("アキ、キャルが来た")
        self.assertEqual(res_outer.masked_jp, "[[G_PL_9303]]が来た")
        self.assertEqual(res_outer.stutter_skips, [])
        self.assertEqual(res_outer.active_unmasked_terms, [])


if __name__ == "__main__":
    unittest.main()
