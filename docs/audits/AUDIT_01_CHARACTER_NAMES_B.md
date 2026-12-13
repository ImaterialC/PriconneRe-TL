# Audit 01-B — Character Names: targeted narrative expansion

Status: READ-ONLY TRANSLATION AUDIT / PARTIAL CORPUS. Date: 2026-12-14. Baseline master ecc69062ca9e1431f699cbdc4b51326fe12a5153. Policy: PR #70; previous checkpoint: PR #74 (9087a405b70fc2f512430adc2bd08ae62374c4cd). No live translation changes. Audit 01 is not complete.

## Scope and counts

Reconfirmed master at the pinned commit. Tree inventory: 1,829 .txt blobs under src/BepInEx/Translation/en/Text/, tree not truncated. A fresh local git ls-remote attempt failed with "Could not resolve host: github.com". Used GitHub connector to read 24 distinct complete Text files not in 01-A. Targeted selection from prior search leads, not random or representative sampling.

| Metric | 01-A | 01-B | Cumulative |
|---|---:|---:|---:|
| Text files fully read | 11 | 24 | 35 |
| Physical split entries (including trailing empty entry where present) | 7466 | 10209 | 17675 |
| Candidate literal mappings | 7182 | 9516 | 16698 |
| Raw selected variant matches | 141 | 93 | 234 |
| Explicit false-positive exclusions in this slice | — | 3 | 3 |
| Remaining candidate matches after these exclusions | 141 | 90 | 231 |

Counts are heuristic candidate occurrences, not confirmed defects or unique rows. Previous 01-A matches were not all revalidated here. 35/1829 = 1.91% file coverage; 1794 files remain. Other/unit_names.txt from 01-A is separate, excluded from these totals. No extrapolation to full corpus.

Method: same named spelling variants as 01-A, case-insensitive Unicode letter/number boundaries, JP substring and EN candidate phrase on same literal JP=EN record. Split at first equals; skip leading r:, sr:, //, # and lines without equals. Escaped newline/tab treated as whitespace for EN matching. This is not an aligned parser and cannot establish speaker/target identity. Multiple names on one record can inflate counts. Selected variants only; new discoveries tracked separately. JP substring collisions, TLNotes and ordinary words require context review.

## Per-file register

All paths below relative to src/BepInEx/Translation/en/Text/. All positions are physical baseline lines. ×2 denotes two matched occurrences on the same row. "None" means no selected variant matched, not a clean-file verdict. Three protected matches are identified in section below.

| File | Split entries | Literal mapping candidates | Selected variant → canonical | Count | Positions |
|---|---:|---:|---|---:|---|
| Story/Character/KokkoroS/6StarSKokkoro.txt | 314 | 310 | Karyl → Kyaru | 5 | 17,34,46,242,299 |
| Story/Seasonal/202608 5th Raid/Raid5th.txt | 409 | 391 | Karyl → Kyaru | 6 | 32,119,135×2,145,147 |
| same | | | Nana → Naana | 3 | 78,357×2 |
| same | | | Lily → Riri | 1 | 88 |
| same | | | Kuka → Kuuka | 2 | 355,365 |
| Event/97/97_event.txt | 88 | 76 | Rurui → Lului | 1 | 86 |
| Story/3_/Arc 3 Chapter 10/Episode 3 - The great villain's revival!.txt | 144 | 142 | Rurui → Lului | 1 | 35 |
| Event/97/97_0a.txt | 20 | 20 | Kyoka → Kyouka | 1 | 18 |
| Event/_02. Event Name.txt | 396 | 181 | Kyoka → Kyouka | 3 | 371,372,373 |
| Story/Seasonal/202608 5th Raid/Extra85Anniv.txt | 215 | 112 | Rurui → Lului | 1 | 140 |
| same | | | Lili → Riri | 1 | 182 |
| Event/99/ReBirthEventStory.txt | 827 | 785 | Lily → Riri | 1 | 488 |
| same | | | Clear → Quria | 1 | 554 |
| Story/3_/Arc 3 Chapter 16/Part3Epilogue.txt | 289 | 268 | Lily → Riri | 5 | 17,90,91,109,220 |
| same | | | Wyrm → Wurm | 2 | 152,153 |
| Story/3_/LittleGuidanceSecondHalf.txt | 574 | 549 | Clear → Quria (EXCLUDED; ordinary game term) | 2 | 93,202 |
| same | | | Nephy Nella → Nephi Nela | 8 | 237,316,325,326,327,342,414,447 |
| same | | | Wyrm → Wurm | 1 | 308 |
| same | | | Ho-ou → Ho-oh | 1 | 342 |
| same | | | Lily → Riri | 1 | 350 |
| same | | | Nana → Naana | 8 | 423,425,427,429,438,444,458,462 |
| Story/Character/QuriaV/ValklearBonds.txt | 348 | 325 | Wyrm → Wurm | 1 | 113 |
| same | | | Lily → Riri | 1 | 125 |
| Story/Character/LuckyLilac/LuckyLilac.txt | 306 | 296 | Karyl → Kyaru | 1 | 42 |
| Story/3_/Arc 3 Chapter 11/ErosionOfJusticeP2.txt | 754 | 746 | Karyl → Kyaru | 1 | 301 |
| Story/Seasonal/Extra 8 Aniv/8 Aniv.txt | 54 | 52 | Karyl → Kyaru | 2 | 27,32 |
| Event/78/ReZeroSummEvent.txt | 933 | 933 | Kyoka → Kyouka | 1 | 402 |
| Story/Character/LLTrio/LLTrioBonds.txt | 525 | 502 | Kyoka → Kyouka | 1 | 106 |
| Story/Character/EmiliaS/SummerEmi.txt | 429 | 427 | Kyoka → Kyouka | 1 | 262 |
| Event/79/AlkesFirstEvent.txt | 996 | 950 | Wyrm → Wurm | 6 | 502,506,524,527,540,632 |
| Event/93/YuivsMisora.txt | 959 | 901 | Wyrm → Wurm | 1 | 437 |
| Story/Seasonal/2025 birthday/WyrmBDay.txt | 19 | 15 | None in bilingual mappings; heading noted separately | 0 | — |
| Story/Seasonal/2026 BirthDay/WyrmBDay.txt | 19 | 15 | None in bilingual mappings; heading noted separately | 0 | — |
| Story/3_/Arc 3 Chapter 8/Episode 2 - Breakfast before the Meeting.txt | 106 | 106 | Nana → Naana | 14 | 2,48,49,52,58,59,77,83,87,91,96,98,99,101 |
| same | | | Canon → Kanon | 1 | 65 |
| Event/104/Happy Team M.I.C. Event.txt | 615 | 590 | Nana → Naana | 3 | 113,116,120 |
| same | | | Cleuru → Kururu (EXCLUDED; translator note) | 1 | 129 |
| Event/87/KanonMagnificentRevengeEvent.txt | 870 | 824 | Nana → Naana | 2 | 358,658 |
| same | | | Nephy Nella → Nephi Nela | 1 | 555 |

## Retained candidate counts by variant

| Historical form → canonical | Count |
|---|---:|
| Nana → Naana | 30 |
| Karyl → Kyaru | 15 |
| Wyrm → Wurm | 11 |
| Lily → Riri | 9 |
| Nephy Nella → Nephi Nela | 9 |
| Kyoka → Kyouka | 7 |
| Rurui → Lului | 3 |
| Kuka → Kuuka | 2 |
| Lili → Riri | 1 |
| Clear → Quria | 1 |
| Ho-ou → Ho-oh | 1 |
| Canon → Kanon | 1 |
| Total | 90 |

## Context verification and protected matches

- LittleGuidanceSecondHalf.txt L93 and L202: source ゲームクリア means game completion, not the character Quria. Both Clear matches are false positives. Do not change them.
- Event/104/Happy Team M.I.C. Event.txt L129: the dialogue already uses Kururu, while an embedded TLNote explicitly mentions the official spelling Cleuru. Preserve that intentional contrast; review translator notes separately if desired. Not a character-name mismatch.
- Event/99/ReBirthEventStory.txt L554: クリアちゃん= CLEAR! (with source punctuation); a personal call to Quria, unlike the ordinary game completion examples above. Review casing and honorific preservation as separate concerns.
- Story/Character/EmiliaS/SummerEmi.txt L262: both Kyouka-chan and Kyoka-chan appear in the same English record. Replace only the reviewed variant span.
- Event/87/KanonMagnificentRevengeEvent.txt L358: 頭ナーナさん is an idiomatic comparison using Naana's name; L658 is an imitation of Naana. Both are contextual candidates, not mechanical substitutions.
- Full name Nephy Nella is distinct from the explicitly approved nickname Nella-chan (PR #73). Do not generalize Nella → Nela.

## New leads outside the selected-variant totals

| Location | Observation | Recommendation / boundary |
|---|---|---|
| Story/Seasonal/202608 5th Raid/Extra85Anniv.txt L182 | クリアちゃん is Clia-chan; same row contains Lili-chan and Presia-chan | Clia → Quria is an additional spelling candidate; Lili already counted. Presia is outside approved Volume I exceptions; record for later verification. |
| Story/3_/LittleGuidanceSecondHalf.txt L308 | リーザ translated as Lisa; full name policy Liza Freyja and 1_Names.txt L200 リーザ=Liza | Lisa → Liza candidate in confirmed character context, not a global Lisa replacement. |
| Story/Seasonal/2025 birthday/WyrmBDay.txt L1 | English-only heading Wyrm's Birthday | Wurm's Birthday candidate; verify whether heading is metadata before editing. |
| Story/Seasonal/2026 BirthDay/WyrmBDay.txt L1 | English-only heading Wyrm's Birthday | Same; distinct file, repeated heading. Do not rename path. |

These four leads are not included in 90 or 231. English-only headings are not JP=EN mappings. No automatic corrections, no file renames, no alias metadata changes.

## Next checkpoint / efficient full-corpus handoff

Connector fetches support bounded batches but do not provide a complete local checkout in this environment. Reading 1,794 remaining files one by one is inefficient. Preferred: a read-only local scan from the pinned commit, using the approved glossary (PR #70) and per-file occurrence ledger with source and target spans, matched pattern, line number, occurrence count, manual-review flag, and separate nonmapping/alias/translator-note classification. Preserve all raw bytes; write only a report, not translation files. Record actual corpus manifest, successful/failed/skipped paths, exact revision and test cases for protected terms. Continue in separate documentation PRs; corrections need separate approval. No API costs, CI changes or new application needed. Do not claim a full scan until every file is accounted for.
