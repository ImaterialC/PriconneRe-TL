# Audit 01-D — Full Corpus Character Name Audit

Status: **READ-ONLY EXECUTION CHECKPOINT — INCOMPLETE MANIFEST COVERAGE (1,828 / 1,829 Text files scanned; 1 UTF-8 decode failure; 1 / 1 alias file scanned)**.
Date: 2026-12-14.
Baseline `master`: `ecc69062ca9e1431f699cbdc4b51326fe12a5153`.
Policy reference (PR #70): `7045284068da7aa8f29987cdcafa8eddab2b7904`.
Scanner reference (PR #76): `05eb6074f647545bbf39d46038436c59ca71a388`.

> **Coverage honesty notice:** The scanner read all 1,830 expected Git blobs from the pinned baseline (`1,829` Text `.txt` blobs + `1` alias blob `Other/unit_names.txt`) with zero silently skipped paths, but exited with code `2` (`complete_text_read: false`, `complete_manifest_read: false`) because `src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt` failed strict UTF-8 decoding at byte offset `4748`. No active translations, Japanese source keys, textures, workflows, or `master` were modified.

---

## 1. Executive summary and verdict

- **Execution verdict:** **Substantially complete with explicit 1-file decode failure (Exit Code `2`).** Across the pinned baseline `ecc69062ca9e1431f699cbdc4b51326fe12a5153`, `1,828 / 1,829` Text `.txt` files (`99.95%`) and `1 / 1` alias metadata file (`Other/unit_names.txt`) were successfully decoded and scanned (`40,484,832` bytes; `247,353` physical lines; `220,704` literal mappings; `635` alias mappings; `2,683` regex rules; `4,420` nonmapping lines; `18,911` blank/comment lines).
- **Failed file:** `src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt` (Git blob `57e3f8654f9f5fc0ad7e7642d0522f61e831dbd4`) failed with `'utf-8' codec can't decode byte 0x81 in position 4748: invalid start byte`. Direct read-only inspection with replacement decoding shows 33 lines where line 33 contains a missing newline before `お参り=A Heart-Pounding Shrine Visit` with a truncated UTF-8 byte (`\x81\xae` from `の`); none of its 33 lines contain non-canonical Volume I character-name variants (`エリカ` on lines 26, 30, and 31 is already `Erika`).
- **Total findings:** `1,572` rows emitted across `189` distinct files (`180` files with selected-variant candidates):
  - `1,289` counted selected-variant candidates (`3` `exact_key_candidate` + `1,286` `context_review`)
  - `251` `short_name_lead_review` (`リーザ` → `Lisa` lead outside `リーザ・フレイヤ`)
  - `20` `realworld_policy_review` (`Text/Character/5_NamesStory.txt` given-name-first/macron examples)
  - `7` alias metadata findings (`5` `alias_primary_order_review` + `2` `alias_canonical_absent_review` in `Other/unit_names.txt`)
  - `3` explicitly isolated protected matches (`2` `protected_game_term_review` + `1` `protected_translator_note_review`)
  - `2` `heading_review` (`Wyrm's Birthday` in 2025/2026 `WyrmBDay.txt`)
  - `0` `exact_key_unrecognized_review`
- **Critical Audit 01-E triage takeaway:** Heuristic matches are **not** confirmed defects. In particular, `130` of `145` `Clear → Quria` `context_review` rows, all `3` `Tear → Tia` rows, and the `1` `Navi → Nebbia` row are confirmed false positives; conversely, corpus `git grep` exposed `34` lines with unflagged hyphenated/shortened/escaped `Nephi Nela` variants (`Nephy-Nella`, `Nephi-Nela`, `Nefi-Nera`, `Nefi\=Nera`, `Nefi`) and several unflagged English-only headings (`Warmdrache Wyrm`, `Kuka`, `Nana's Birthday`, etc.).

---

## 2. Repository and policy provenance

| Artifact | Reference / Branch | Pinned Commit / Blob Hash |
|---|---|---|
| Repository | `ImaterialC/PriconneRe-TL` | `https://github.com/ImaterialC/PriconneRe-TL.git` |
| Translation baseline (`master`) | `master` | `ecc69062ca9e1431f699cbdc4b51326fe12a5153` |
| Glossary policy (PR #70) | `docs/glossary-character-names` | `7045284068da7aa8f29987cdcafa8eddab2b7904` |
| Policy file SHA-256 | `docs/glossary/VOLUME_I_CHARACTER_NAMES.md` | `71f22cebe682d22b9db0563009789b3c105a7290c451e437b6d4b8c580584c81` |
| Scanner toolset (PR #76) | `tools/audit-character-names-readonly` | `05eb6074f647545bbf39d46038436c59ca71a388` |
| Scanner script blob | `tools/audit/scan_character_names.py` | `e735d522804c7a4b16862b6da5954a3ee70e1bf6` |
| Scanner test suite blob | `tools/audit/test_scan_character_names.py` | `04d356f4a9649406fda4c4ced5e37c9545f119d1` |
| Prior partial checkpoint (PR #74) | `docs/audit-01-character-names` | `9087a405b70fc2f512430adc2bd08ae62374c4cd` |
| Prior partial checkpoint (PR #75) | `docs/audit-01-character-names-b` | `207b395bf4a68e2fc113b51c1b429b3705d8a76f` |

---

## 3. Preflight results

- **Remote identity:** `origin` → `https://github.com/ImaterialC/PriconneRe-TL.git` (fetch/push).
- **Main working tree:** Branch `master`, `HEAD = ecc69062ca9e1431f699cbdc4b51326fe12a5153`, `git status --short` clean before execution.
- **Runtime environment:** Windows, Git `2.51.0.windows.1`, Python `3.15.1` (satisfies Python 3.9+ requirement).
- **Commit availability:** Fetched `tools/audit-character-names-readonly` (`05eb6074f647545bbf39d46038436c59ca71a388`), `docs/glossary-character-names` (`7045284068da7aa8f29987cdcafa8eddab2b7904`), `docs/audit-01-character-names`, and `docs/audit-01-character-names-b`. Verified all three pinned commits resolve to `commit` objects.
- **Worktree isolation:** Created detached scanner worktree at `..\priconne-audit-tool` pointing to `05eb6074f647545bbf39d46038436c59ca71a388`. Verified exact Git blob hashes of `scan_character_names.py` and `test_scan_character_names.py`.

---

## 4. Test execution results

Command executed:

```powershell
py -3 -B ..\priconne-audit-tool\tools\audit\test_scan_character_names.py -v
```

- **Result:** **7 / 7 tests passed** in `0.609s` (`OK`), exit code `0`.
  - `test_policy` — ok
  - `test_exact_and_unrecognized` — ok
  - `test_ordinary_words_and_notes` — ok
  - `test_spans_and_repeated_names` — ok
  - `test_record_types` — ok
  - `test_extra_leads_and_name_scope` — ok
  - `test_pinned_git_integration_and_no_writes` — ok
- **Independent code verification (`scan_character_names.py`):**
  - Reads immutable Git blobs via `git ls-tree -r -z --full-tree` and `git cat-file blob` from `--ref`; never reads working-tree translation files.
  - Loads canonical spelling decisions from `--policy-ref:docs/glossary/VOLUME_I_CHARACTER_NAMES.md` and validates exact schema alignment with `VARIANTS`.
  - Separates blank/`//`/`#` comments (`blank_or_comment`), `r:`/`sr:` rules (`regex_rule`), non-mapping lines (`nonmapping`), `Other/unit_names.txt` (`alias_mapping`), and `JP=EN` mappings (`literal_mapping`).
  - Preserves RHS character offsets via length-preserving `re.sub(r"\\[nrt]", "  ", text)`.
  - Catches decode/Git/blob errors explicitly, writes `"status": "failed"` to `manifest.jsonl`, increments `*_failed`, and returns exit code `2` when incomplete.
  - Enforces output directory outside the scanned repository and non-preexisting (`mkdir(parents=True, exist_ok=False)`).
  - Contains no replacement, rewrite, or Git-mutating functionality.

---

## 5. Full corpus coverage statistics

Command executed from repository root:

```powershell
py -3 -B ..\priconne-audit-tool\tools\audit\scan_character_names.py --repo . --ref ecc69062ca9e1431f699cbdc4b51326fe12a5153 --policy-ref 7045284068da7aa8f29987cdcafa8eddab2b7904 --output ..\priconne-audit-01d-report
```

- **Exit code:** `2`
- **Elapsed wall time:** `40.669s`
- **Generated external report files (`..\priconne-audit-01d-report`):**
  - `manifest.jsonl`: `1,830` records, `642,274` bytes, SHA-256 `7ef8b4825d4ef6441a1e65f759c204acd0501e00e6b0a7586a2381b48bebc584`
  - `findings.jsonl`: `1,572` records, `770,634` bytes, SHA-256 `e2f1a4050bb62c9c521326841ed9833c824d04d28b0faafa4616d79b08ece0b6`
  - `summary.json`: `129` lines, `2,667` bytes, SHA-256 `62a51d74fd647224f146c1fc885cb3896a7605c2b08fe42721e48994c82d6cd`

| Metric | Value | Notes |
|---|---:|---|
| Expected Text `.txt` blobs | 1,829 | Verified exact set equality against `git ls-tree` (3 `.bak2` files in `Text/` excluded by `.txt` filter) |
| Expected alias blobs | 1 | `src/BepInEx/Translation/en/Other/unit_names.txt` |
| Total manifest entries | 1,830 | 0 duplicates; 0 silently skipped files |
| Text files scanned | 1,828 | 99.95% of expected Text files |
| Text files failed | 1 | `src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt` (blob `57e3f8654f9f5fc0ad7e7642d0522f61e831dbd4`) |
| Alias files scanned / failed | 1 / 0 | 100% |
| `complete_text_read` / `complete_manifest_read` | `false` / `false` | Blocked solely by `98_GnPEvent.txt` |
| Total scanned bytes | 40,484,832 | Across 1,829 successfully decoded blobs |
| Total physical lines scanned | 247,353 | Sum of all `record_counts` across scanned blobs |
| `literal_mapping` lines | 220,704 | `89.23%` of scanned lines |
| `blank_or_comment` lines | 18,911 | `7.65%` |
| `nonmapping` lines | 4,420 | `1.79%` |
| `regex_rule` lines | 2,683 | `1.08%` (`r:` / `sr:`, never flagged) |
| `alias_mapping` lines | 635 | `0.26%` (`Other/unit_names.txt`) |
| Integrity checks | Pass | 0 bad manifest refs; 0 invalid lines/RHS spans; `summary.json` reconciles 100% with `findings.jsonl` |

**Failed file diagnostic (`Text/Event/98/98_GnPEvent.txt`):**
- Error: `'utf-8' codec can't decode byte 0x81 in position 4748: invalid start byte` (`4,789` bytes total).
- Root cause: On line 33 of 33, `...okay?♪\n` is immediately followed without a physical newline by `\x81\xaeお参り=A Heart-Pounding Shrine Visit` (missing leading `\xe3` byte from `の`).
- Impact on character-name audit: Replacement-decoded inspection of all 33 lines confirms no non-canonical Volume I character names (`エリカ` on lines 26, 30, and 31 is already `Erika`).

---

## 6. Candidate counts by character and historical spelling

The `1,289` counted selected-variant occurrences (`3` `exact_key_candidate` + `1,286` `context_review`) break down across the 21 Volume I canonical entries as follows:

| Canonical Character | Observed Historical Variant | `exact_key_candidate` | `context_review` | Total | Assessment / Signal Quality |
|---|---|---:|---:|---:|---|
| **Naana** | `Nana` | 0 | 521 | **521** | High-signal narrative/title hits across 52 files |
| **Wurm** | `Wyrm` | 0 | 210 | **210** | High-signal character hits across 29 files (verify any generic dragon/wyrm uses in 01-E) |
| **Quria** | `Clear` | 0 | 145 | **145** | **130/145 (`89.7%`) are false positives** (quest/UI clear); **15** refer to Quria |
| **Quria** | `Clia` | 0 | 1 | **1** | Valid candidate (`Extra85Anniv.txt:182`) |
| **Nephi Nela** | `Nephy Nella` | 0 | 141 | **141** | High-signal; note `34` additional hyphenated/short `Nefi`/`Nephy-Nella`/`Nephi-Nela` lines missed |
| **Riri** | `Lili` | 0 | 45 | **45** | High-signal (`1` uses `莉々` alias in `RiriV_Sum.txt:8`) |
| **Riri** | `Lily` | 0 | 23 | **23** | High-signal (`1` uses `莉々` alias in `ValkyrieLily.txt:340`) |
| **Kuuka** | `Kuka` | 1 | 62 | **63** | High-signal (`5_NamesStory.txt:215` exact key + narrative/title hits) |
| **Ho-oh** | `Ho-ou` | 0 | 51 | **51** | High-signal |
| **Ho-oh** | `Houou` | 0 | 6 | **6** | Review context (`N81-9.txt:10` contrasts `Ho-oh-chan` vs `Houou`) |
| **Kyaru** | `Karyl` | 0 | 26 | **26** | High-signal |
| **Kyouka** | `Kyoka` | 0 | 21 | **21** | High-signal (`SummerEmi.txt:262` mixes `Kyouka-chan` and `Kyoka-chan`) |
| **Ryuuji** | `Ryuji` | 0 | 13 | **13** | High-signal (`Event/74/74_Intimacy.txt` etc.) |
| **Illya** | `Ilya` | 0 | 11 | **11** | High-signal |
| **Lului** | `Rurui` | 1 | 3 | **4** | High-signal (`1_Names.txt:167` + 3 story/event lines) |
| **Tia** | `Tear` | 0 | 3 | **3** | **3/3 (`100%`) false positives** (`Dragon's Tear` ×2, `Frost Tear` ×1) |
| **Kanon** | `Canon` | 0 | 2 | **2** | High-signal (`82_Sub.txt:80`, `Episode 2 - Breakfast before the Meeting.txt:65`) |
| **Liza Freyja** | `Lisa Freyja` | 1 | 0 | **1** | Exact key (`1_Names.txt:196`); separate `251` `Lisa` leads in `short_name_lead_review` |
| **Erika** | `Erica` | 0 | 1 | **1** | Multi-name entry (`5_NamesStory.txt:533`: `Miho & Maho & Erica`) |
| **Nebbia** | `Navi` | 0 | 1 | **1** | **1/1 (`100%`) false positive** (`Navi Fairy` co-occurring with `Nebbia` in `Dive Astrum`) |
| **Kururu, Lou, Emi, Euros** | — | 0 | 0 | **0** | `0` selected-variant candidates (`Kururu` has `1` `protected_translator_note_review`) |
| **Total** | — | **3** | **1,286** | **1,289** | — |

---

## 7. Candidate counts by file category and review class

### By review class (`findings.jsonl` = 1,572 rows)

| Finding `kind` | Count | Share | Meaning |
|---|---:|---:|---|
| `context_review` | 1,286 | 81.81% | Variant match on non-exact or multi-token record |
| `short_name_lead_review` | 251 | 15.97% | `リーザ` (excluding `リーザ・フレイヤ`) paired with `Lisa` across 29 files |
| `realworld_policy_review` | 20 | 1.27% | Policy-derived given-name-first/macron candidates (`5_NamesStory.txt`) |
| `alias_primary_order_review` | 5 | 0.32% | Canonical form present in `Other/unit_names.txt`, not first token |
| `exact_key_candidate` | 3 | 0.19% | Exact single-key name table mismatch (`1_Names.txt:167,196`, `5_NamesStory.txt:215`) |
| `alias_canonical_absent_review` | 2 | 0.13% | Canonical form absent from `Other/unit_names.txt` (`Rurui`, `Lisa Freyja`) |
| `protected_game_term_review` | 2 | 0.13% | `ゲームクリア` → `clear` isolated (`LittleGuidanceSecondHalf.txt:93,202`) |
| `heading_review` | 2 | 0.13% | Hardcoded `Wyrm's Birthday` non-mapping heading (`WyrmBDay.txt:1` ×2) |
| `protected_translator_note_review` | 1 | 0.06% | `Cleuru` inside `TLNote:` (`Happy Team M.I.C. Event.txt:129`) |
| `exact_key_unrecognized_review` | 0 | 0.00% | No exact JP keys had unrecognized non-variant EN |

### By corpus category

Categories with `0` findings are grouped at the bottom; `189` of `1,830` manifest files contain at least one finding (`180` contain selected-variant candidates).

| Corpus Category | Files | All Findings | Selected Variants (`exact_key` + `context_review`) |
|---|---:|---:|---:|
| `Text/Story/3_/` | 96 | 569 | 442 |
| `Text/Event/` | 401 | 369 | 347 |
| `Text/Story/Character/` | 281 | 303 | 243 |
| `Text/Story/Seasonal/` | 139 | 118 | 71 |
| `Text/ (root)` | 62 | 64 | 64 |
| `Text/Mission/` | 6 | 31 | 31 |
| `Text/Character/` | 363 | 30 | 10 |
| `Text/Story/Quest/` | 29 | 24 | 24 |
| `Text/Home Screen/` | 224 | 21 | 21 |
| `Other/unit_names.txt` | 1 | 7 | 0 |
| `Text/Abyss Battle/` | 1 | 6 | 6 |
| `Text/Story/2_/` | 19 | 4 | 4 |
| `Text/DawnLabyrinth/` | 6 | 4 | 4 |
| `Text/Story/Tower of Luna/` | 11 | 4 | 4 |
| `Text/Dimension/` | 4 | 3 | 3 |
| `Text/Enemy/` | 15 | 3 | 3 |
| `Text/Settings/` | 19 | 3 | 3 |
| `Text/GuildHouse/` | 37 | 2 | 2 |
| `Text/Item/` | 11 | 2 | 2 |
| `Text/Adventure/` | 7 | 1 | 1 |
| `Text/Caravan/` | 5 | 1 | 1 |
| `Text/MiniGames/` | 5 | 1 | 1 |
| `Text/Story/Dungeon/` | 4 | 1 | 1 |
| `Text/System/` | 3 | 1 | 1 |
| All other `Text/` categories (25 categories) | 101 | 0 | 0 |
| **Total** | **1,830** | **1,572** | **1,289** |

---

## 8. Highest-priority affected files

Top 20 files ranked by total findings (and separately noting non-selected queues):

| Rank | File (relative to `src/BepInEx/Translation/en/`) | Selected Variants | Other Findings | Total | Primary Variants / Review Classes |
|---:|---|---:|---:|---:|---|
| 1 | `Text/Event/92/GreatDetectiveofPurgatory.txt` | 124 | 0 | 124 | `Nana` (109), `Nephy Nella` (15) |
| 2 | `Text/Story/Character/Naana/NanaBonds.txt` | 87 | 0 | 87 | `Nana` (84), `Kuka` (3) |
| 3 | `Text/Event/102/ToBeConnectedEventStory.txt` | 48 | 13 | 61 | `Wyrm` (44), `Nephy Nella` (4), `Lisa` lead (13) |
| 4 | `Text/Story/Character/Liza/LisaStories.txt` | 1 | 57 | 58 | `Lisa` lead (57), `context_review` (1) |
| 5 | `Text/Story/3_/Arc 3 Chapter 14/AlshatTemptationPart2.txt` | 39 | 7 | 46 | `Wyrm` (38), `Karyl` (1), `Lisa` lead (7) |
| 6 | `Text/Story/3_/Arc 3 Chapter 13/A3Ch13Chapters1-3Substory.txt` | 29 | 13 | 42 | `Nana` (20), `Wyrm` (8), `Nephy Nella` (1), `Lisa` lead (13) |
| 7 | `Text/Event/82/NewYearGeoGehennaEvent.txt` | 41 | 0 | 41 | `Nephy Nella`, `Nana`, `Ho-ou` |
| 8 | `Text/Story/3_/Arc 3 Chapter 6/Episode 3-1 - Substory XXIII - Eureka! The Clumsy Detective.txt` | 40 | 0 | 40 | `Nana` (40) |
| 9 | `Text/Story/3_/Arc 3 Chapter 9/Episode 11.txt` | 39 | 0 | 39 | `Nana` (22), `Karyl` (9), `Wyrm` (7), `Ho-ou` (1) |
| 10 | `Text/Story/3_/LittleGuidanceSecondHalf.txt` | 19 | 18 | 37 | `Nephy Nella` (8), `Nana` (8), `Wyrm` (1), `Ho-ou` (1), `Lily` (1), `Lisa` lead (16), `protected_game_term` (2) |
| 11 | `Text/Story/3_/Arc 3 Chapter 10/Episode 3-2 - RI.txt` | 33 | 0 | 33 | `Kuka` (33) |
| 12 | `Text/en_story_titles.txt` | 33 | 0 | 33 | `Kuka` (19), `Kyoka` (14) |
| 13 | `Text/Event/95/GrandCruRoyalEventStoryFULL.txt` | 31 | 0 | 31 | `Nephy Nella` / `Ho-ou` / `Nana` |
| 14 | `Text/Story/3_/Arc 3 Chapter 9/Episode 7-10.txt` | 27 | 0 | 27 | `Nephy Nella` / `Nana` / `Wyrm` |
| 15 | `Text/Story/Character/LyraelP/PerfectLyraelStories.txt` | 27 | 0 | 27 | `Wyrm` (27) |
| 16 | `Text/Character/5_NamesStory.txt` | 6 | 20 | 26 | `Kuka` (2, incl. 1 exact), `Nana` (2), `Erica` (1), `Ilya` (1), `realworld_policy_review` (20) |
| 17 | `Text/Story/Seasonal/202608 5th Raid/EndVisionBossesOpening.txt` | 8 | 18 | 26 | `Clear` / `Lily` / `Wyrm` + `Lisa` lead (18) |
| 18 | `Text/Story/Seasonal/202608 5th Raid/EndVisionBossesOpening (1).txt` | 7 | 18 | 25 | Near-duplicate of #17 (`Clear` / `Lily` + `Lisa` lead (18)) |
| 19 | `Text/Story/Character/Ho-ou/Ho-ouStories.txt` | 21 | 0 | 21 | `Ho-ou` (21) |
| 20 | `Text/Story/Character/WurmW/WarmdracheWyrm.txt` | 21 | 0 | 21 | `Wyrm` (21) |

---

## 9. Representative findings with exact file and line references

All paths below are relative to `src/BepInEx/Translation/en/`; RHS spans are half-open Unicode code-point indices into `en`.

1. **Exact name-table keys (`exact_key_candidate`):**
   - `Text/Character/1_Names.txt:167` — `ルルィ=Rurui` → `Lului`
   - `Text/Character/1_Names.txt:196` — `リーザ・フレイヤ=Lisa Freyja` → `Liza Freyja`
   - `Text/Character/5_NamesStory.txt:215` — `空花=Kuka` → `Kuuka`
2. **Repeated mentions within one record:**
   - `Text/Event/92/GreatDetectiveofPurgatory.txt:27` — `ナーナこそ...ナーナのことも...` emits two `Nana → Naana` spans (`[24,28]` and `[104,108]`).
   - `Text/Story/Character/EmiliaS/SummerEmi.txt:262` — mixes `Kyouka-chan` and `Kyoka-chan` in one record; only `Kyoka` (`[24,29]`) is flagged.
3. **Multiple characters within one record:**
   - `Text/Event/102/ToBeConnectedEventStory.txt:551` — `ヴルムちゃんっ！\nリーザさんも...` emits `Wyrm → Wurm` (`[30,34]`, `context_review`) and `Lisa → Liza` (`[41,45]`, `short_name_lead_review`).
4. **Stutters, escaped newlines, and contextual aliases:**
   - `Text/Story/Character/Naana/NanaBonds.txt:22` — `ナ、ナーナ……` / `"Ugh...! N-Nana's..."` (`[10,14]`) detected across hyphenated stutter boundary.
   - `Text/Story/Character/RiriV/RiriV_Sum.txt:8` & `Text/Story/Character/RiriV/ValkyrieLily.txt:340` — `莉々` flagged with `unverified_source_alias: true` (`Lili` / `LILY`).
   - `Text/Story/Character/Liza/LisaStories.txt:14` — `リーザ・ヴェーダ` (`Lisa Veda`) caught under `short_name_lead_review` (`Lisa → Liza`, `[91,95]`).
5. **Valid Quria (`Clear` / `Clia`) character hits:**
   - `Text/Story/3_/Arc 3 Chapter 16/PickYour PrincessScenes.txt:171,174`, `ReAlize4to6.txt:118,290,292,384`, `RealizeEpisodes7to9.txt:247`, `Event/89/SummerAnemosSummerQualia.txt:469`, `Event/99/ReBirthEventStory.txt:554`, `Story/Character/MisoraS/SMisoraStories.txt:277`, `Story/Seasonal/202608 5th Raid/Countdown85.txt:90`, `EndVisionBossesOpening.txt:213,238`, `EndVisionBossesOpening (1).txt:172,197` (`15` `Clear` rows), plus `Extra85Anniv.txt:182` (`Clia-chan`).
6. **Alias metadata (`Other/unit_names.txt`):**
   - `alias_canonical_absent_review` (2): L104 `ルルィ=Rurui`, L128 `リーザ・フレイヤ=Lisa Freyja`.
   - `alias_primary_order_review` (5): L6 `キャル=Karyl;Kyaru`, L16 `キョウカ=Kyoka;Kyouka`, L83 `ネビア=Navi;Nebbia;Nebia`, L89 `ネフィ＝ネラ=Nefi-Nera;...`, L93 `ヴルム=Wyrm;...`.
7. **Other Volume I variants confirmed in narrative:**
   - `Event/74/74_Intimacy.txt:6` (`リュウジについて=About Ryuji`), `Story/Quest/N81-9.txt:10` (`Not Ho-oh-chan, but Houou!`), `Story/Character/Ho-ou/Ho-ouStories.txt:5` (`Ho-ou Hunters`), `Story/Character/NephyB/BNephyBonds.txt:10` (`Nephy Nella`), `Event/97/97_event.txt:86` (`Rurui`), `Story/2_/Chapter_10.txt:1177` (`Ilya`), `Event/82/82_Sub.txt:80` (`Canon`).

---

## 10. Protected matches and false positives

### Explicitly protected (verified across full corpus)

- **`Nella-chan` (Ballot E):** `17` occurrences in `Text/` (`git grep -F Nella-chan`); **0 findings**.
- **`R'lyeh` (Cthulhu lore / incantation):** `2` occurrences in `Text/` (`Event/97/VillainessEvent.txt:692` and `Story/Character/Lului/LuluiBonds.txt:119`, JP `るるいえ`); **0 findings**.
- **`Cleuru` in translator note:** `1` occurrence in `Text/` (`Event/104/Happy Team M.I.C. Event.txt:129`); **1 `protected_translator_note_review`**, excluded from selected-variant counts.
- **`ゲームクリア` game-clear term:** `2` occurrences isolated as `protected_game_term_review` (`Story/3_/LittleGuidanceSecondHalf.txt:93,202`).
- **Regex entries (`r:` / `sr:`) and Japanese source keys:** `2,683` regex lines skipped (`0` findings); JP source keys immutable.

### Confirmed false positives inside `context_review`

Because the scanner matches JP substrings and English tokens independently on the same record, **134 of the 1,286 `context_review` rows (`10.4%`)** are confirmed false positives:

1. **`Clear → Quria` non-character uses (`130 / 145` rows):** `scan_character_names.py` only strips `"ゲームクリア"`, so ordinary mission/quest/UI/dialogue uses of `クリア` (`イベントクエストを1回クリアしよう`, `初回クリア`, `クリアパーティ`, `クリア報酬`, `オールクリア`, `☆3クリア`, `クリアまで`, `通信魔法のチャンネル、全てクリア` in `Wyrm.txt:237`, `ここはクリアね` in `Gunner Saren Bonds.txt:111`, etc.) were classified as `context_review` instead of `protected_game_term_review`. Top noisy files: `Mission/Event.txt` (13), `Mission/Daily.txt` (12), `Chapter4UI.txt` (9), `Schedule book.txt` (7), `202604GnPCollab.txt` (7), `Abyss Battle.txt` (5), `7.5Limited Mission.txt` (5).
2. **`Tear → Tia` skill/equipment names (`3 / 3` rows):**
   - `Text/Character/HomareNY.txt:10` (`ドラゴンズティアー=Dragon's Tear`)
   - `Text/Event/77/Bewitching Fairy - The Shadow dancing in the Midsummer Garden.txt:583` (`ドラゴンズティア──=Dragon's Tear──`)
   - `Text/Item/Equipment.txt:217` (`氷涙弓フリージングティア=Frost Tear`)
3. **`Navi → Nebbia` compound-line collision (`1 / 1` row):**
   - `Text/Event/83/Dive Astrum Episode 0 Opening.txt:31` contains both `ナビ妖精` (`Navi Fairy`) and `ネビア` (`Nebbia`) in the same line; `"Nebbia"` is already canonical and `"Navi"` translates `ナビ妖精`.

---

## 11. Comparison against Audit 01-A/B

Comparing the exact `35` Text files (`11` from PR #74 + `24` from PR #75) plus `Other/unit_names.txt`:

| Slice | Text Files | Physical Lines | Literal Mappings | PR #74/#75 Raw → Retained | 01-D Selected Variants | 01-D Other Queues (on same 35 Text files) |
|---|---:|---:|---:|---:|---:|---|
| Audit 01-A (PR #74) | 11 | 7,466 | 7,182 | 141 → 141 | **141** (`3` exact + `138` context) | `20` `realworld_policy_review` |
| Audit 01-B (PR #75) | 24 | 10,209 | 9,516 | 93 → 90 (3 excluded) | **91** (`91` context) | `26` `short_name_lead_review`, `2` `protected_game_term_review`, `2` `heading_review`, `1` `protected_translator_note_review` |
| **Cumulative 35 files** | **35** | **17,675** | **16,698** | **234 → 231** | **232** | **53** separate queue/protected rows |

Why counts differ cleanly between 01-A/B and 01-D:
1. **Newly detected variant (`+1`):** `Extra85Anniv.txt:182` (`Clia-chan` → `Quria`) was listed as an uncounted "new lead" in 01-B (`90`), and is now counted (`91`, cumulative `232`) because PR #76 added `"Clia"` to `VARIANTS["Quria"]`.
2. **Protected matches retained explicitly (`3`):** `LittleGuidanceSecondHalf.txt:93,202` and `Happy Team M.I.C. Event.txt:129` remain explicitly emitted as `protected_game_term_review` (`2`) and `protected_translator_note_review` (`1`) rather than silently dropped.
3. **Lead queues formalized:** 01-B's `Lisa → Liza` and `Wyrm's Birthday` leads are emitted as `short_name_lead_review` (`26` in the 35-file set; `251` corpus-wide) and `heading_review` (`2`); 01-A's `19` + `Kuuka Tomi` real-world name order examples are emitted as `20` `realworld_policy_review`.
4. **Full-corpus expansion:** Beyond the 35 files (`232` selected variants), scanning the remaining `1,793` readable Text files added **`1,057`** selected-variant candidates (`1,289` total) and **`225`** additional `short_name_lead_review` leads (`251` total).

---

## 12. Scanner limitations and discovered defects

Corpus cross-checks (`git grep` on `ecc69062ca9e1431f699cbdc4b51326fe12a5153`) revealed the following scanner blind spots and defects to account for before Audit 01-E:

1. **False-negative Nephi Nela variants (`34` missed lines in `Text/`):** `VARIANTS["Nephi Nela"]` only lists space-separated `"Nephy Nela"`, `"Nephi Nella"`, `"Nephy Nella"`. It misses:
   - `Nephy-Nella` (hyphenated, `12` lines, e.g., `Event/82/NewYearGeoGehennaEvent.txt:94,102,106,177,872`, `Event/103 Uma/103_UmaSp.txt:195`, `Story/3_/Arc 3 Chapter 9/Episode 7-10.txt:109,230`)
   - `Nephi-Nela` (hyphenated, `9` lines in `Story/3_/Arc 3 Chapter 5/Arc3_Chapter5.txt:102,113,124,597,680,724,738,759,771`)
   - `Nefi-Nera`, escaped `Nefi\=Nera`, and standalone `Nefi` (`13` lines across `Event/82/82_Sub.txt:70,71,74,75,85,89`, `Event/95/95_Event.txt:14`, `Event/95/95_Sub.txt:21,65`, `Home Screen/Kanon_HS.txt:5,8`, `Extra85Anniv.txt:122`, `Title.txt:489`)
   - Note also: `spaces()` only masks `\\[nrt]`, not `\=`, so `Nefi\=Nera` is split into separate word tokens.
2. **Hardcoded `heading_review` (`Wyrm's Birthday` only):** Non-mapping English-only headings outside `"Wyrm's Birthday"` are missed, including `Text/Home Screen/2_Birthday_1.txt:84` (`Kuka`), `Text/Story/Character/WurmW/WarmdracheWyrm.txt:1` (`Warmdrache Wyrm`), `Text/Story/Character/Naana/NanaBonds.txt:1` (`Kadono Nana Bonds`), `Text/Story/Seasonal/2026 BirthDay/NanaBDay.txt:1` (`Nana's Birthday`), `Text/Story/Seasonal/2025 birthday/NephyNellaBDay.txt:1`, and `Text/Story/Character/NephyB/BNephyBonds.txt:1`.
3. **Narrow `protected_game_term_review` filter:** Stripping only `"ゲームクリア"` leaves `130` quest/mission/UI `Clear` hits in `context_review`.
4. **No JP-compound exclusion for `ティア` or `ナビ`:** Causes `3` `Dragon's Tear` / `Frost Tear` false positives and `1` `Navi Fairy` compound-line collision.
5. **Single strict-UTF-8 decode failure (`98_GnPEvent.txt`):** Causes exit code `2` and blocks scanning lines 1–32 of that file automatically.
6. **Out-of-scope policy leads observed in corpus (not defects in Volume I scanner, tracked for Volume II / 01-E):** `Vikara` (`6` lines, e.g., `5_NamesStory.txt:629`, `Event/62/11 Vikala & Suzuna.txt:4`, `14 Vikala & Yukari.txt:27`, `62_Preview.txt:15`, `Home Screen/DjeetaWarloc_HS.txt:6`) and `Shefy` (`1` line, `5_NamesStory.txt:681`), plus additional non-listed real-world full-name rows in `5_NamesStory.txt` (e.g., `L144`, `L255`, `L305`).

---

## 13. Working-tree integrity verification

- Original repository (`c:\[Gacha]\PriconneRe-TL`) remained on branch `master` at `ecc69062ca9e1431f699cbdc4b51326fe12a5153` throughout execution.
- Post-scan `git status --short` in the original repository returned empty (zero modified, staged, or untracked translation, asset, workflow, or config files).
- All scanner work and full report outputs (`manifest.jsonl`, `findings.jsonl`, `summary.json`) were isolated to external directories (`..\priconne-audit-tool` and `..\priconne-audit-01d-report`), and this documentation report was committed on an independent branch (`docs/audit-01-character-names-d`).

---

## 14. Recommendations for Audit 01-E — Findings Review

1. **Triage `findings.jsonl` into high-confidence vs. exclusion buckets before any edit PR:**
   - **Batch-exclude known false positives:** the `130` game-term/UI `Clear` rows, the `3` `Tear` item/skill rows, and `Dive Astrum Episode 0 Opening.txt:31` (`Navi Fairy`).
   - **Retain protected rows untouched:** `protected_translator_note_review` (`1`), `protected_game_term_review` (`2`), `Nella-chan` (`17`), and `R'lyeh` (`2`).
   - **Review `Other/unit_names.txt` (`7` rows) separately** against XUnity lookup/first-token consumer behavior before altering alias ordering.
2. **Patch `98_GnPEvent.txt` line 33 encoding/newline defect** in a tiny, separate hygiene PR (restoring `\xe3` on `の` and splitting the missing newline) so future corpus scans achieve `1,829 / 1,829` (`100%`) UTF-8 coverage.
3. **Supplement `findings.jsonl` with the `34` missed `Nephi Nela` lines** (`Nephy-Nella`, `Nephi-Nela`, `Nefi-Nera`, `Nefi\=Nera`, `Nefi`) and the unflagged `2_Birthday_1.txt:84` (`Kuka`) / non-mapping headings when scoping correction PRs.
4. **Verify contextual splits before editing:**
   - Check `short_name_lead_review` (`251` `Lisa` rows) and `Liza Veda` (`LisaStories.txt:14`) against maintainer intent for `リーザ`.
   - Check `N81-9.txt:10` (`Ho-oh-chan` vs `Houou`) and `SummerEmi.txt:262` (`Kyouka-chan` + `Kyoka-chan`) span-by-span.
   - Check `EndVisionBossesOpening.txt` vs `EndVisionBossesOpening (1).txt` (near-duplicate files) and `5_NamesStory.txt` `realworld_policy_review` (`20` rows) before applying edits.
5. **Preserve all restrictions in correction PRs:** never alter JP keys, never rename file/folder paths (`WyrmBDay.txt`, `ValkyrieLily.txt`, `WarmdracheWyrm.txt`, `NanaBonds.txt`, `LisaStories.txt`), and keep Volume II / `Vikara` / `Shefy` / honorifics / nicknames in separate review slices.

---

## Regenerating the complete JSONL ledger locally

From a full clone of `ImaterialC/PriconneRe-TL` at `ecc69062ca9e1431f699cbdc4b51326fe12a5153`:

```powershell
git fetch origin tools/audit-character-names-readonly docs/glossary-character-names
git worktree add --detach ..\priconne-audit-tool 05eb6074f647545bbf39d46038436c59ca71a388
py -3 -B ..\priconne-audit-tool\tools\audit\test_scan_character_names.py
py -3 -B ..\priconne-audit-tool\tools\audit\scan_character_names.py --repo . --ref ecc69062ca9e1431f699cbdc4b51326fe12a5153 --policy-ref 7045284068da7aa8f29987cdcafa8eddab2b7904 --output ..\priconne-audit-01d-report
```
