# Localization Master Glossary — Volume II / Ballot C

Status: maintainer-approved checkpoint, 2026-12-14. Overall nickname census remains OPEN / INCOMPLETE. Scope: Ballot C only. Evidence baseline: `ecc69062ca9e1431f699cbdc4b51326fe12a5153` in this repository. This document is a localization policy record, not a translation patch, and does not authorize mass replacements or asset migrations.

## Canonical decisions

All 18 rows below are approved by the maintainer. Counts are historical targeted-sample observations, not repository totals; some are matches on bilingual lines rather than one-to-one aligned occurrences. Counts are not votes that override explicit decisions. Paths in evidence are relative to `src/BepInEx/Translation/en/Text/`. Lines are examples, not a complete occurrence index.

| Speaker / target | Japanese | Canonical English | Observed alternatives and counts | Evidence examples |
|---|---|---|---|---|
| Fans / Nozomi | ノゾミン | Nozomin | Nozomin 47; Nozomi 3; elongated forms also exist | Event/37/37_6.txt:71,77,85; Event/37/37_7.txt:7,8,22; Event/79/AlkesFirstEvent.txt:279,285 |
| Sono / Iroha → Louise Marie | ルイちゃん | Lou-chan | Lou-chan 147; Lou 4; Rui 3; Louie 2; Louis-chan 2; Louise 1 | Event/79/AlkesFirstEvent.txt:16,18,34; Event/79/79_Sub.txt:12,16,28; Event/86/86_Event.txt:2,6 |
| → Lou (Manaria) | ルゥちゃん | Lou-chan | Lou-chan 3 in the inspected substory | Story/3_/Arc 3 Chapter 6/Episode 3-1 - Substory XXIII - Eureka! The Clumsy Detective.txt:25,79,112 |
| Inori → Ayumi | アユアユ | Ayu-Ayu | AyuAyu 67; Ayu-Ayu 26; Ayuu Ayuu 2; Ayu ayuu 1; other forms | Event/49/InvisibleStealersEvent.txt:188–195; Story/Character/InoriPT/InoriPT_2.txt:20,25; Event/49/49_Event.txt:3,11 |
| Inori → Kaya | カヤぴぃ | Kaya-pii | Kayapii 24; Kaya-P 8; Kaya-pii 6; Kaya-pi 4 | Event/49/InvisibleStealersEvent.txt:64,65; Story/2_/Chapter_15.txt:299,381; Story/3_/Arc_3_Chapter_2.txt:1290,1323 |
| Hatsune → Shiori | シオリン / しおりん | Shiorin | Shiorin 14; Shiori 6 | Home Screen/Hatsune_HS.txt:7,23; Event/1/1_0.txt:13,15 |
| Mahiru → Shiori | シオシオ | Shio-shio | Shio-shio 24; Shioshio 3; Shishio 1 | Event/61/61_Dears_Main_Story.txt:42,45; Story/3_/Arc_3_Chapter_3.txt:1223,1234 |
| Mahiru → Rin | リンリン | Rin-rin | Rin-rin 12; Rinrin 1 | Story/2_/Chapter_12.txt:176,652; Story/3_/Arc_3_Chapter_3.txt:1223,1234 |
| Mahiru → Lima | リマリマ | Lima-lima | Lima-Lima 3; Rimarima 1; elongated form 1 | Story/2_/Chapter_12.txt:44,720; Story/3_/Arc_3_Chapter_3.txt:1266 |
| → Yuni (contextual slang) | パイセン | Paisen | Paisen 7; Senpai also observed, not counted | Event/37/37_2.txt:8,44; Event/37/37_6.txt:108,137,196 |
| Chieru → Yuni | ユニちゃん先輩 | Yuni-chan-senpai | Yuni-chan-senpai 1; Yuni-chan's senior 1 | Event/37/37_2.txt:77; Event/37/37_5.txt:142 |
| Iroha → Homunculus | ホムちゃん | Homu-chan | Homu-chan 6; Hom-chan 3 | Event/86/AlcesTwilightEvent.txt:293,294,672; Event/86/86_Event.txt:39,43,59 |
| Fubuki → Yamato | ヤマ姉 | Yama-nee | Yama-nee 5; Yamato 2; Yamane and Yama-sis observed | Event/80/80_Boss.txt:16,28; Event/80/80_EventStory.txt:52,169,656 |
| Fubuki → Mad Joe | ムダ毛ワニ | Scruffy Croc | Hairy Croc 2; Useless Crocodile 2; Hyper-useless Crocodile 1; other forms; Scruffy Croc proposed anew | Event/80/80_EventStory.txt:207–209,323,351; Event/80/80_Boss.txt:28,43 |
| Kariza → Riri | むっつりメイデン | Closet-Perv Maiden | Deviant Damsel 3; Sulky Maiden 2; Closet-Perv Maiden proposed anew | Event/76/76_2.txt:28–31; Event/76/76_4.txt:72; Story/3_/Arc 3 Chapter 12/Arc3Chapter12Part2.txt:411,425 |
| Fans → Kagami | カガミ様 | Kagami-sama | Mr. Kagami 19; Kagami 1; Kagami-sama proposed anew | Event/55/Favo_Love_Grand_Gathering_The_Ultimate_Festival_and_a_Girls_Hidden_Obsession.txt:154,157,427 |
| → Kariza | カリザきゅん | Kariza-kyun | Kariza-kyun 10; Kariza-kun 1 | Event/76/76_2.txt:14,22,31; Story/3_/Arc 3 Chapter 12/Arc3Chapter12Part2.txt:378,384 |
| → Daigo | ダイコンさん | Daikon-san | Observed Daikon-san; full count not performed | Event/71/71_Log3.txt |

## Decision notes

- Ayu-Ayu and Kaya-pii are explicit maintainer selections, not sample-majority forms.
- Lou-chan is intentionally shared by two distinct characters; maintain separate Japanese keys and stable identities. Do not conflate Louise Marie and Lou.
- Scruffy Croc supersedes the tentative Hairy Croc selection. The JP term refers to unwanted hair; the dialogue calls attention to Joe's crest-like headwear, not his usefulness. Proposed extension Hyper Scruffy Croc for ハイパームダ毛ワニ remains a candidate, not a separate approved decision.
- Closet-Perv Maiden is the final maintainer selection. The translation preserves Maiden (Alter Maiden reference) and the inferred teasing sense of むっつり; this is a contextual interpretation rather than a universal translation of the word. Do not apply to unrelated dialogue.
- Daikon-san retains the deliberate name joke directed at Daigo.
- Retain source-intended stutters, deliberate misnamings, honorific stacks and context; do not normalize them as ordinary typos. Never replace plain names or generic terms globally.
- Stable DB IDs and some speaker attributions have not yet been verified against original structured story data. Arrow labels above are contextual, not a substitute for IDs.

## Unapproved discoveries / follow-up

Chierun (ちえるん), Golden Gale (金色の疾風), Steel Saint (鋼の聖女), Zozominonno-kun (ゾゾミノンノ君, deliberate misnaming), Living Storm (歩く竜巻), Leviathan of the Water Current (水流のレビアタン), Darling (ダーリン), Uncle/Mister (おじちゃん), and Lou-chan-san (ルゥちゃんさん) remain discovery candidates or contextual forms, not new Ballot C approvals. Verify target and speaker; count the full corpus locally in later scoped audits. The nickname “Die” was not verified by the targeted search; absence from search is not proof of absence.

## Checkpoint boundary

Ballot C decisions are closed; overall Volume II census is not. No translation source, texture, workflow, game asset or release changes. Earlier Volume I and Ballots A/B are separate documentation slices, not included here. Future audits should use small PRs, keep evidence and pending issues, and not require paid AI APIs.
