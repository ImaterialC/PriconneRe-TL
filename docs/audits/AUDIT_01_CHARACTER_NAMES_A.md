# Audit 01-A — Character Names: name tables, story titles, and targeted dialogue

Status: READ-ONLY TRANSLATION AUDIT / PARTIAL CORPUS, correction approval pending. Date: 2026-12-14. Baseline master ecc69062ca9e1431f699cbdc4b51326fe12a5153. Policy source: PR #70 (7045284068da7aa8f29987cdcafa8eddab2b7904). No translation files changed. This is a bounded first slice, not completion of Audit 01.

## Scope and method

Repository tree at baseline: 8,408 entries, not truncated; 1,829 .txt blobs under src/BepInEx/Translation/en/Text/. This slice inspected 11 complete Text files (7,466 physical lines including trailing split entries, 7,182 candidate literal mappings), plus Other/unit_names.txt (680 split lines, 635 candidate mappings). Code search also provided targeted leads, not complete counts. Local clone was unavailable because github.com could not be resolved in the execution environment. Full-corpus counts, stable speaker IDs, textures, regex rules and cross-asset validation are outstanding.

Counting: split each physical line at first equals, skip lines without equals and lines beginning (after optional whitespace) with r:, sr:, // or #; search selected JP substrings and count case-insensitive whole EN variants on same record (Unicode letter/number boundaries; honorific hyphens allowed). This heuristic is not one-to-one alignment, does not handle every escaped separator, can count mixed-context names and generic words, and misses stutters or unspecified variants. Counts below are observed candidate variant occurrences, not proven exhaustive violations. All listed line positions refer to pinned baseline. Paths in tables relative to src/BepInEx/Translation/en/.

## A. High-confidence display-name correction candidates

Exact records (8) in the two name tables; proposed EN only, never alter JP keys. Full-name order for Kuuka is separately policy-derived, not separately confirmed.

| Path | Line | JP | Current EN | Proposed EN |
|---|---:|---|---|---|
| Text/Character/1_Names.txt | 167 | ルルィ | Rurui | Lului |
| Text/Character/1_Names.txt | 196 | リーザ・フレイヤ | Lisa Freyja | Liza Freyja |
| Text/Character/5_NamesStory.txt | 213 | 遠見空花 | Tomi Kuka | Kuuka Tomi (policy-derived order; spelling Kuuka approved) |
| Text/Character/5_NamesStory.txt | 215 | 空花 | Kuka | Kuuka |
| Text/Character/5_NamesStory.txt | 533 | ミホ・マホ・エリカ | Miho & Maho & Erica | Miho & Maho & Erika |
| Text/Character/5_NamesStory.txt | 548 | モニカ・イリヤ | Monika & Ilya | Monika & Illya |
| Text/Character/5_NamesStory.txt | 686 | ナーナ・ホウオウ | Nana & Ho-oh | Naana & Ho-oh |
| Text/Character/5_NamesStory.txt | 700 | ナーナ・アラクネ | Nana & Arachne | Naana & Arachne |

Story titles (33 candidate occurrences, all 33 rows in Text/en_story_titles.txt):
- Kyoka -> Kyouka (14): 579,581,583,585,587,589,591,593,1347,1349,1351,1353,2049,2692.
- Kuka -> Kuuka (19): 691,693,695,697,698,699,701,703,704,705,706,1203,1204,1205,1206,1207,1208,1209,1210. L706 and 1210 use 空花, not クウカ; preserve punctuation and titles.

These 41 display-table/title matches are separate from narrative matches. No correction executed.

## B. Narrative candidate evidence (100 occurrences in 8 inspected files)

| File | Variant -> canonical | Count | Physical lines (all matched rows for this pattern) |
|---|---|---:|---|
| Text/Story/2_/Chapter_10.txt | Karyl -> Kyaru | 2 | 416,428 |
| same | Ilya -> Illya | 1 | 1177 |
| Text/Story/3_/Arc 3 Chapter 9/Episode 11.txt | Karyl -> Kyaru | 9 | 39,40,56,67,73,125,128,158,161 |
| same | Wyrm -> Wurm | 7 | 191,203,205,222,230,279,282 |
| same | Nana -> Naana | 22 | 304,307,308,309,313,315,316,318,322,323,325,342,348,352,358,359,376,379,395,396 |
| same | Ho-ou -> Ho-oh | 1 | 399 |
| Text/Story/3_/Arc 3 Chapter 10/Episode 3-2 - RI.txt | Kuka -> Kuuka | 33 | 2,4,5,10,11,18,19,21,22,23,24,28,31,32,33,37,39,40,41,45,47,48,49,55,56,57,59,62,63 |
| Text/Story/Character/Lului/LuluiBonds.txt | Nephy Nella -> Nephi Nela | 1 | 157 |
| Text/Story/Character/RiriV/ValkyrieLily.txt | Lily -> Riri | 2 | 142,340 |
| Text/Story/Character/WurmW/WarmdracheWyrm.txt | Wyrm -> Wurm | 21 | 12,32,75,84,101,108,110,114,125,126,140,141,155,159,160,161,171,173,177,184,199 |
| Text/Event/82/82_Sub.txt | Canon -> Kanon | 1 | 80 |
| Text/Event/97/VillainessEvent.txt | selected variants | 0 | none under tested patterns |

Narrative rows are review candidates; preserve capitalization, stutters, honorifics and semantic context. Nephy Nella is a full-name mismatch and does not invalidate approved nickname Nella-chan. Lily on JP 莉々 is a real-world name occurrence; verify identity and source scope before editing. No global replacement of common words. Aggregate selected candidate counts (41 table/title + 100 narrative = 141): Kuuka 54, Kyouka 14, Kyaru 11, Naana 24, Wurm 28, Illya 2, Lului 1, Liza Freyja 1, Erika 1, Ho-oh 1, Riri 2, Nephi Nela 1, Kanon 1. No sampled mismatch for other explicit forms is NOT a global pass.

## C. Real-world naming policy — separate manual-review queue

All rows below in Text/Character/5_NamesStory.txt. Given-name-first is approved policy; individual examples are policy-derived, not separate ballots. Check original identities and romanization before correction. Kuuka full name already in A; do not add it again to totals.

| Line | JP | Current | Policy-derived candidate |
|---:|---|---|---|
| 14 | 百地希留耶 | Momochi Kiruya | Kiruya Momochi |
| 18 | 阿賀斗紫布菜 | Agato Shifuna | Shifuna Agato |
| 22 | 草野優衣 | Kusano Yui | Yui Kusano |
| 26 | 春咲ひより | Harusaki Hiyori | Hiyori Harusaki |
| 27 | 春咲 | Harusaki Hiyori | Harusaki (surname-only source; do not expand) |
| 30 | 士条怜 | Shijo Rei | Rei Shijō |
| 31 | 士条 | Shijo | Shijō |
| 34 | 模索路晶 | Mosakuji Akira | Akira Mosakuji |
| 66 | 氷川鏡華 | Hikawa Kyouka | Kyouka Hikawa |
| 124 | 北条綾音 | Hōjō Ayane | Ayane Hōjō |
| 159 | 藤堂秋乃 | Tōdō Akino | Akino Tōdō |
| 163 | 大神美冬 | Ōgami Mifuyu | Mifuyu Ōgami |
| 225 | 真行寺由仁 | Shinyōji Yuni | Yuni Shinyōji |
| 233 | 黒江花子 | Kuroe Hanako | Hanako Kuroe |
| 237 | 遠野帆稀 | Tōno Homare | Homare Tōno |
| 245 | 鬼道 嘉夜 | Kidou Kaya | Kaya Kidō |
| 246 | 鬼道 | Kidou | Kidō |
| 273 | 千里真那 | Senri Mana | Mana Senri |
| 277 | 現士見似々花 | Utsushimi Neneka | Neneka Utsushimi |

19 additional policy-derived rows (16 full names, 3 surname-only rows) outside the 141 count. L10 棗こころ=Kokoro Natsume already follows order. Additional unreviewed full-name order candidates exist (e.g. L144 喜屋武香織=Kyan Kaori, L255 阿賀斗善=Agato Zen, L305 鬼道大吾=Kidou Daigo); do not invent new canonical spellings here.

## D. Extra typo leads (not Volume I explicit exceptions)

Text/Character/5_NamesStory.txt L629 ビカラ・カリン=Vikara & Karin -> Vikala & Karin (compare 1_Names.txt L129 ビカラ=Vikala); L681 シェフィ・キャル=Shefy & Kyaru -> Sheffy & Kyaru (compare 1_Names.txt L75 シェフィ=Sheffy). Violet is already correct at 1_Names.txt L168; historical Violtet lead not verified in these name tables. Keep these separate from counts and approve before correcting.

## E. Protect alias/search metadata and unrelated words

Other/unit_names.txt contains semicolon-separated forms, e.g. L6 キャル=Karyl;Kyaru, L83 ネビア=Navi;Nebbia;Nebia, L104 ルルィ=Rurui, L128 リーザ・フレイヤ=Lisa Freyja. Other rows contain abbreviations and class/guild aliases. Treat file as separate semantic contract until consumer/first-token behavior verified. Do not delete aliases or rewrite first token blindly. Candidate follow-up: ensure canonical lookup/display form present if required while keeping backward-compatible search aliases. Not included in 141. Other observed historical alias rows: Karyl L6,176,213,228,320,408,496,596,653; Kyoka L16,174,217,238,330,418,506,611,650; Kuka L30,170,252,344,432,520,585; Clear L78,300,392,480,568,588,591,659; Lily/Lili L80,302,394,482,570,590,593,661; Wyrm L93,674; Canon L106; Tear L117.

R'lyeh is also a lore/place/incantation string (LuluiBonds.txt L119, source るるいえ); it is NOT the character ルルィ there. Clear is a quest UI verb, Lily a flower, Tear a noun/skill term, Canon an ordinary English term. Protect all unrelated uses. File paths WyrmBDay.txt, ValkyrieLily.txt and Wyrm.txt are not localized display text and must not be renamed in this audit.

## F. Remaining coverage / next checkpoint

Only 11/1829 Text files fully inspected for this slice (0.60% by file count); 1818 remaining before whole-corpus completion. Code-search leads (not counted): Karyl in Story/Character/KokkoroS/6StarSKokkoro.txt and Story/Seasonal/202608 5th Raid/Raid5th.txt; Kyoka in Event/97/97_0a.txt and Event/_02. Event Name.txt; Rurui in Event/97/97_event.txt and Arc 3 Chapter 10/Episode 3 - The great villain's revival!.txt. Search results may omit occurrences. Next read-only slice should inventory remaining Text corpus with a local checkout or bounded connector batches and produce per-file positions, counts, and risk categories. Pin baseline and do not conflate aliases, generic words or missing-name translations. No paid API or new workflow required. Correction PR must be separately approved; preserve JP keys, encoding/line endings, placeholders, markup, and non-target spans. Do not merge this draft automatically.
