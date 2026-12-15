# Audit 01-E — Findings Triage & Correction Preparation

Status: **READ-ONLY REVIEW & CORRECTION PREPARATION COMPLETE — CORRECTION APPROVAL GATE**.
Date: 2026-12-14.
Baseline `master`: `ecc69062ca9e1431f699cbdc4b51326fe12a5153`.
Policy basis at the time of this audit: PR #70 (`7045284068da7aa8f29987cdcafa8eddab2b7904`), PR #71 (`docs/glossary-ballot-a`), PR #72 (`docs/glossary-ballot-b`), PR #68 (`docs/glossary-ballot-c`), PR #69 (`docs/glossary-kishi-audit`), PR #73 (`docs/glossary-ballot-e`).
Prior audit checkpoints: PR #74 (`01-A`), PR #75 (`01-B`), PR #76 (`01-C` scanner), PR #77 (`01-D`, updated at `958e2d1a349a058d6927daef045e610be387c278`).

> **Scope & stop-gate notice:** Zero active translations, Japanese source keys, textures, aliases, workflows, or `master` files were modified. Detailed reviewed ledgers and batch manifests are preserved externally under `C:\[Gacha]\priconne-audit-01e-report\`.

---

## 1. Executive verdict

- **Triage coverage:** **100% (`1,572 / 1,572`)** of the original Audit 01-D findings in `C:\[Gacha]\priconne-audit-01d-report\findings.jsonl` were individually verified against pinned Git blobs at `ecc69062ca9e1431f699cbdc4b51326fe12a5153` and assigned one mutually exclusive disposition, with `0` span errors and `0` intra-line replacement overlaps.
- **Confirmed false positives (`PROTECTED`):** Revalidation confirmed **135** false positives inside the `1,289` selected-variant candidates (`131` ordinary `Clear` — `130` quest/mission/UI clear plus `Event/89/SummerAnemosSummerQualia.txt:469` `"loud and clear"` alongside already-canonical `"Lady Quria"` — `3` skill/item `Tear`, and `1` compound-line `Navi Fairy`), plus the `3` explicitly isolated protected findings (`138` `PROTECTED` total). Excluding the `135` false positives leaves **`1,154`** remaining selected-variant candidates (plus `251` verified `Lisa → Liza` leads).
- **Supplemental recovery:** Read-only full-corpus searches recovered **91** supplemental items (`35` missed `Nephi Nela`/`Nefi` variant occurrences across `34` rows; `4` `Luluy`; `1` `Kouka`; `1` `Hoou`; `9` `Lisa Veda` overlap cross-references; `12` `斜` → `Nana` occurrences across `11` rows; `6` `Vikara`; `1` `Shefy`; `21` additional non-mapping headings/comments; and `1` `BLOCKED` UTF-8 failure record).
- **F-04 Audit 01-D report fix applied:** Recomputing all categories from `manifest.jsonl` confirmed the top 24 rows sum to `1,749` and the grouped 25 zero-finding categories sum to **`81`** (`1,749 + 81 = 1,830`), not `101`. Updated `docs/audits/AUDIT_01_CHARACTER_NAMES_D.md` on existing PR #77 (`docs/audit-01-character-names-d`, commit `958e2d1a349a058d6927daef045e610be387c278`, also fixing the trailing `4` in `summary.json`'s SHA-256).
- **Correction readiness:** **`1,421`** span-verified, non-overlapping replacements across **`1,353`** unique physical lines (`1,386` original + `35` supplemental) are staged across **Batches A, B, and C** awaiting maintainer authorization, alongside **Batch D** (`28` `MANUAL_REVIEW` + `45` `POLICY_PENDING` across original/supplemental), **Batch E** (`30` `METADATA_REVIEW`), and **1 standalone encoding-hygiene task** (`98_GnPEvent.txt`).

---

## 2. Review coverage and reconciled statistics

Verified SHA-256 hashes of `C:\[Gacha]\priconne-audit-01d-report\` inputs before processing:
- `manifest.jsonl` (`1,830` lines): `7ef8b4825d4ef6441a1e65f759c204acd0501e00e6b0a7586a2381b48bebc584`
- `findings.jsonl` (`1,572` lines): `e2f1a4050bb62c9c521326841ed9833c824d04d28b0faafa4616d79b08ece0b6`
- `summary.json` (`129` lines): `62a51d74fd647224f146c1fc885cb3896a7605c2b08fe42721e48994c82d6cd4`

External Audit 01-E outputs written to `C:\[Gacha]\priconne-audit-01e-report\`:
- `reviewed_findings.jsonl` (`1,572` lines, `1,424,053` bytes, SHA-256 `b07309b0b490a62ef6c73db79057b6149f5349b4212956dc962a8cc3f091a8b6`)
- `supplemental_findings.jsonl` (`91` lines, `82,504` bytes, SHA-256 `929f4a6ea462f89700eb6c8e91185f9d6723c25f5449202caf45bd27d6369a23`)
- `proposed_batches.json` (`1,696,300` bytes, SHA-256 `b9d65ba0e18bc5f2c33442f2467c9d4e8872a71e248e0d64c5dc7dbb208fc7b1`)
- `triage_summary.json` (`2,414` bytes, SHA-256 `cfcb4bde37a6950d61f80b2c1f9e0cf4230e9815b8ee3fb86578d584b3ae8366`)

**F-04 manifest category reconciliation:** Recomputing directly from `manifest.jsonl` (`1,830` entries) yields `1,749` files across the 24 itemized categories plus **`81`** files across the remaining 25 zero-finding categories (`1,749 + 81 = 1,830`).

---

## 3. Disposition counts

Every original finding (`1,572`) and supplemental item (`91`) receives exactly one mutually exclusive disposition:

| Disposition | Original (`01-D`) | Supplemental (`01-E`) | Combined | Meaning |
|---|---:|---:|---:|---|
| `READY_FOR_APPROVAL` | 1,386 | 35 | **1,421** | Span, JP identity, canonical spelling, and context verified (`1,353` unique lines; `0` overlaps) |
| `MANUAL_REVIEW` | 17 | 11 | **28** | Mixed lines, idioms, lowercase/escaped artifacts, compound titlecards, or overlap cross-refs |
| `PROTECTED` | 138 | 0 | **138** | Confirmed false positives (`135`) + isolated game term (`2`) + TLNote (`1`) |
| `METADATA_REVIEW` | 9 | 21 | **30** | Search aliases (`7` in `Other/unit_names.txt`) + non-mapping headers/comment (`23`) |
| `POLICY_PENDING` | 22 | 23 | **45** | Policy-derived real-world order (`20`), `莉々` (`2`), `斜` (`12`), `Nefi` (`4`), `Vikara` (`6`), `Shefy` (`1`) |
| `BLOCKED` | 0 | 1 | **1** | Malformed UTF-8 blob (`src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt`) |
| **Total** | **1,572** | **91** | **1,663** | **100% reconciled (`0` unreviewed)** |

---

## 4. Confirmed false positives and protected invariants (F-01)

1. **`Clear → Quria` non-character uses (`131` `context_review` rows → `PROTECTED`):**
   - `130` quest, mission, achievement, UI, and dialogue completion uses of `クリア` (e.g., `Mission/Event.txt`, `Mission/Daily.txt`, `Chapter4UI.txt`, `Schedule book.txt`, `202604GnPCollab.txt`, `Gunner Saren Bonds.txt:111`, `Wyrm.txt:237`).
   - `1` additional false positive caught during revalidation: `Text/Event/89/SummerAnemosSummerQualia.txt:469` (`"I see... Lady Riri, I have perceived your resolve loud and clear. Lady Quria is truly blessed..."`) — `"clear"` is ordinary English while `"Lady Quria"` is already canonical on the same line.
   - Only `14` `Clear` rows (`Event/99/ReBirthEventStory.txt:554`, `PickYour PrincessScenes.txt:171,174`, `ReAlize4to6.txt:118,290,292,384`, `RealizeEpisodes7to9.txt:247`, `SMisoraStories.txt:277`, `Countdown85.txt:90`, `EndVisionBossesOpening.txt:213,238`, `EndVisionBossesOpening (1).txt:172,197`) plus `1` `Clia` row (`Extra85Anniv.txt:182`) refer to Quria.
2. **`Tear → Tia` skill/equipment names (`3` rows → `PROTECTED`):**
   - `Text/Character/HomareNY.txt:10` (`ドラゴンズティアー=Dragon's Tear`)
   - `Text/Event/77/Bewitching Fairy - The Shadow dancing in the Midsummer Garden.txt:583` (`ドラゴンズティア──=Dragon's Tear──`)
   - `Text/Item/Equipment.txt:217` (`氷涙弓フリージングティア=Frost Tear`)
3. **`Navi → Nebbia` compound-line collision (`1` row → `PROTECTED`):**
   - `Text/Event/83/Dive Astrum Episode 0 Opening.txt:31` (`ナビ妖精` → `"Navi Fairy"`, while `ネビア` is already `"Nebbia"`).
4. **Explicitly preserved protections (`0` changes proposed):**
   - `Text/Story/3_/LittleGuidanceSecondHalf.txt:93,202` (`ゲームクリア` → `protected_game_term_review`, `2`)
   - `Text/Event/104/Happy Team M.I.C. Event.txt:129` (`TLNote:` `Cleuru` → `protected_translator_note_review`, `1`)
   - `Nella-chan` (`17` corpus occurrences, Ballot E approved), `R'lyeh` (`2` Cthulhu-lore occurrences: `VillainessEvent.txt:692`, `LuluiBonds.txt:119`), `r:`/`sr:` regex rules (`2,683` lines), Japanese source keys, and `Other/unit_names.txt` historical search aliases.

---

## 5. Supplemental findings and deduplication results (F-02 & F-05)

All `91` supplemental records were deduplicated against `findings.jsonl` by `(path, line, rhs_start, rhs_end)` (`0` duplicates):

| Tag / Source | Occurrences | Unique Rows | Disposition / Batch | Notes |
|---|---:|---:|---|---|
| `Nephy-Nella` (`ネフィ＝ネラ`) | 12 | 12 | `READY_FOR_APPROVAL` (Batch C) | Hyphenated full-name variant missed by 01-D |
| `Nephi-Nela` (`ネフィ＝ネラ`) | 9 | 9 | `READY_FOR_APPROVAL` (Batch C) | Hyphenated variant (`Arc3_Chapter5.txt`) |
| `Nefi-Nera` (`ネフィ＝ネラ`) | 8 | 8 | `READY_FOR_APPROVAL` (Batch B: 1, C: 7) | Includes `Text/Title.txt:489` (Batch B) |
| `Nefi\=Nera` (`ネフィ＝ネラ`) | 2 | 2 | `MANUAL_REVIEW` (Batch D) | `Event/82/82_Sub.txt:85,89` (escaped `\=`) |
| Standalone `Nefi` (`ネフィ`) | 4 | 3 | `POLICY_PENDING` (Batch D) | `Kanon_HS.txt:5` (×2), `:8`; `Extra85Anniv.txt:122` — do **not** expand to `Nephi Nela` |
| `Luluy` (`ルルィ`) | 4 | 4 | `READY_FOR_APPROVAL` (Batch C) | `Event/91/91_preview.txt:3,6,12`; `Home Screen/Violet_HS.txt:13` |
| `Kouka` (`クウカ`) | 1 | 1 | `READY_FOR_APPROVAL` (Batch C) | `Arc 3 Chapter 5/Episode 3-2 - Substory XX.txt:61` |
| `Hoou` (`ホウオウ`) | 1 | 1 | `READY_FOR_APPROVAL` (Batch C) | `Arc 3 Chapter 9/Episode 11.txt:325` |
| `Lisa Veda` (`リーザ・ヴェーダ`) | 9 | 9 | `MANUAL_REVIEW` (Batch C overlap ref) | Overlaps on `Lisa` span with 01-D `short_name_lead_review`; compare `Episode 5 - Grace vs. Liza.txt:7` (`Liza Veda`) |
| `Nana` on `斜` / `角野斜` | 12 | 11 | `POLICY_PENDING` (Batch D) | Real-world kanji `斜` (`NaanaSum.txt:4`, `NanaBonds.txt:7,420,426(×2),432,433,440,443,508`, `NanaBDay.txt:9,15`) |
| `Vikara` (`ビカラ`) | 6 | 6 | `POLICY_PENDING` (Batch A: 1, D: 5) | `5_NamesStory.txt:629` + `Event/62/` (`3`) + `DjeetaWarloc_HS.txt:6,7` (`1_Names.txt:129` = `Vikala`) |
| `Shefy` (`シェフィ`) | 1 | 1 | `POLICY_PENDING` (Batch A) | `5_NamesStory.txt:681` (`1_Names.txt:75` = `Sheffy`) |
| Non-mapping headings/comment | 21 | 21 | `METADATA_REVIEW` (Batch E) | English-only headers outside `WyrmBDay.txt` + `Kasumi_Bond_10.txt:47` inline note |
| `98_GnPEvent.txt` decode error | 1 | 1 | `BLOCKED` (Hygiene task) | UTF-8 byte `0x81` at offset `4748` |

**F-05 heading & identity findings:**
- Every heading listed (`Wyrm's Birthday`, `Warmdrache Wyrm Stories`, `Kadono Nana Bonds`, `Nana's Birthday`, `Nephy Nella Shikiba's Birthday`, `B Nephy Nella Bonds`, `Lisa Stories`, `Ho-ou Character Stories`, `Home Screen/2_Birthday_1.txt:84` `'Kuka'`, `EndVisionCharacterDialogue.txt`, `EndVisionBossesOpening*.txt`) lacks an `=` separator and is parsed as `nonmapping` by XUnity — these are **human-authored organizational section/file headers**, not in-game UI display text (and `.github/scripts/character_birthdays.psd1` does not read them).
- `Kadono Nana Bonds` (`NanaBonds.txt:1`) corresponds to `角野斜` (`NanaBonds.txt:426`), Naana's real-world kanji identity; `斜` (`Nana`) is not covered by PR #70's `ナーナ → Naana` decision and must not be blindly converted. Similarly `Nephy Nella Shikiba's Birthday` (`NephyNellaBDay.txt:1`) pairs her avatar name with real-world surname `Shikiba` (`式場`).

---

## 6. Encoding investigation (F-03)

- **Target:** `src/BepInEx/Translation/en/Text/Event/98/98_GnPEvent.txt`, baseline blob `57e3f8654f9f5fc0ad7e7642d0522f61e831dbd4` (`4,789` bytes).
- **Malformed byte range:** Bytes `4748–4749` (`0x81 0xAE`) immediately following `...okay?\xe2\x99\xaa\\n` (literal `\n`) on physical line `33` of `33`:
  `...okay?♪\n\x81\xaeお参り=A Heart-Pounding Shrine Visit`
- **Authoritative Git evidence:**
  - Parent commit `e10e9663dfb9f7840807b1e94cbebd3ea320b669` (`c6139b6f4f99bd3599e08e3b363e1adde8b0ddda~1`) ends on line `42` with intact UTF-8:
    `ドキドキのお参り=A Heart-Pounding Shrine Visit` (matching `src/BepInEx/Translation/en/Text/Character/YuiNY.txt:8` byte-for-byte).
  - Commit `c6139b6f4f99bd3599e08e3b363e1adde8b0ddda` deleted the older `YuiNY` lines and added the Misato greeting at the end, inadvertently truncating `\nドキドキ` plus the leading `0xE3` byte of `の` (`0xE3 0x81 0xAE`), leaving `\x81\xAEお参り=A Heart-Pounding Shrine Visit` fused onto Misato's line without a newline separator.
- **Conclusion:** Diagnosis is **100% confirmed** from Git history without guesswork. Note for the maintainer: `ドキドキのお参り` is originally a `YuiNY` title (`YuiNY.txt:8`), so the standalone hygiene PR can either split and restore `ドキドキのお参り=A Heart-Pounding Shrine Visit` on its own line (with trailing newline) or drop the orphaned `YuiNY` tail if unintended in `98_GnPEvent.txt`. Either way, keep it strictly separate from character-name edits.

---

## 7. Alias consumer investigation (F-07)

IL disassembly of `src/BepInEx/plugins/PriconneTLFixup.dll` (`PriconneTLFixup.Patches.DictPatch`, v1.7.0.0) established the exact runtime contract of `src/BepInEx/Translation/en/Other/unit_names.txt`:

1. **`ReadUnitNameFile()`** reads `BepInEx\Translation\<DestinationLanguage>\Other\unit_names.txt`, splits each line on the first `=`, keys `NameDict` (`Ordinal`) by the exact JP unit name, splits the RHS on `;`, lowercases every non-empty token, strips `"christmas"`, and stores both raw-lowercase and space-stripped arrays (`NameDictWithoutSpaces`).
2. **`DictPatch.Prefix`** (Harmony prefix on `UnitSort.MatchSearchFilter`) normalizes the user's unit search input (`ToLower()`, space-stripped) and checks `StringUtil.StartsWith` across every token in `NameDict[key]` and `NameDictWithoutSpaces[key]`, returning `bool __result`.
3. **Contract answers:**
   - **First token = display name?** **No.** `unit_names.txt` never supplies display text; it returns only a boolean search-filter match.
   - **Solely search aliases?** **Yes.**
   - **Does token order affect lookup precedence?** **No.** Sequential boolean OR (`StartsWith`) across all tokens; order does not alter match results.
   - **Must historical aliases remain supported?** **Yes.** Removing `Karyl`, `Kyoka`, `Kuka`, `Navi`, `Wyrm`, `Rurui`, etc. would break player search queries using legacy/Global names.
4. **Disposition:** All `7` `unit_names.txt` findings are marked **`METADATA_REVIEW`** in **Batch E** (`L104 ルルィ=Rurui` and `L128 リーザ・フレイヤ=Lisa Freyja` should append `;Lului` and `;Liza Freyja` while preserving legacy tokens; `5` `alias_primary_order_review` lines are functionally optional cosmetic reordering).

---

## 8. Ready-for-approval correction batches

### Batch A — Primary display names (`7` `READY_FOR_APPROVAL`, `0` overlaps)

| ID | File | Line | JP Key | Observed → Proposed |
|---|---|---:|---|---|
| `01D-0028` | `Text/Character/1_Names.txt` | 167 | `ルルィ` | `Rurui` → `Lului` |
| `01D-0029` | `Text/Character/1_Names.txt` | 196 | `リーザ・フレイヤ` | `Lisa Freyja` → `Liza Freyja` |
| `01D-0044` | `Text/Character/5_NamesStory.txt` | 215 | `空花` | `Kuka` → `Kuuka` |
| `01D-0052` | `Text/Character/5_NamesStory.txt` | 533 | `ミホ・マホ・エリカ` | `Erica` → `Erika` |
| `01D-0053` | `Text/Character/5_NamesStory.txt` | 548 | `モニカ・イリヤ` | `Ilya` → `Illya` |
| `01D-0054` | `Text/Character/5_NamesStory.txt` | 686 | `ナーナ・ホウオウ` | `Nana` → `Naana` |
| `01D-0055` | `Text/Character/5_NamesStory.txt` | 700 | `ナーナ・アラクネ` | `Nana` → `Naana` |

*(Separate `POLICY_PENDING` typo leads in `5_NamesStory.txt`: `L629 ビカラ・カリン=Vikara & Karin` → `Vikala`, `L681 シェフィ・キャル=Shefy & Kyaru` → `Sheffy`.)*

### Batch B — Story and event titles (`37` `READY_FOR_APPROVAL`)

- `Text/en_story_titles.txt`: `33` rows (`Kuka` → `Kuuka`: `19`; `Kyoka` → `Kyouka`: `14`)
- `Text/Event/_02. Event Name.txt`: `3` rows (`L371–373` `Kyoka` → `Kyouka`)
- `Text/Title.txt`: `1` supplemental row (`L489` `Nefi-Nera` → `Nephi Nela`)

### Batch C — Narrative character names (`1,377` `READY_FOR_APPROVAL` across `139` files; `14` `MANUAL_REVIEW`)

| Canonical Character | `READY_FOR_APPROVAL` (Orig + Supp) | `MANUAL_REVIEW` in Batch C | Notes |
|---|---:|---:|---|
| **Naana** | 517 | 0 | All `Nana` / `NANA` on verified `ナーナ` lines |
| **Liza** | 251 | 0 | `242` standalone `リーザ` + `9` `リーザ・ヴェーダ` (`Lisa Veda` → `Liza Veda`); `9` supplemental `liza_veda` items are `MANUAL_REVIEW` overlap cross-refs only |
| **Wurm** | 209 | 0 | `Wyrm` / `WYRM` on verified `ヴルム` lines |
| **Nephi Nela** | 169 (`141` + `28`) | 0 | `141` `Nephy Nella` + `28` `Nephy-Nella`/`Nephi-Nela`/`Nefi-Nera` |
| **Riri** | 65 | 0 | `44` `Lili` + `21` `Lily`/`LILY` (`莉々` `2` rows held in Batch D `POLICY_PENDING`) |
| **Ho-oh** | 56 (`55` + `1`) | 0 | `51` `Ho-ou`/`HO-OU` + `4` `Houou` + `1` `Hoou` (`N81-9.txt:10` & `Ho-ouStories.txt:154` held in Batch D) |
| **Kuuka** | 36 (`35` + `1`) | 5 | `35` `Kuka` + `1` `Kouka`; `5` lowercase `kuka` in `Episode 3-2 - RI.txt:2,18,62` marked `MANUAL_REVIEW` |
| **Kyaru** | 26 | 0 | `Karyl` / `KARYL` |
| **Ryuuji** | 13 | 0 | `Ryuji` |
| **Quria** | 13 | 0 | `12` `Clear`/`CLEAR` + `1` `Clia` (`Clear Yui` ×2 held in Batch D) |
| **Illya** | 10 | 0 | `Ilya` |
| **Lului** | 7 (`3` + `4`) | 0 | `3` `Rurui` + `4` `Luluy` |
| **Kyouka** | 3 | 0 | `Kyoka` (`SummerEmi.txt:262` held in Batch D) |
| **Kanon** | 2 | 0 | `Canon` |
| **Total** | **1,377** | **14** | Note: `EndVisionBossesOpening (1).txt` (`310` lines) is a truncated near-duplicate of `EndVisionBossesOpening.txt` (`451` lines); confirm whether both files should be edited |

### Batch D — Context-sensitive and real-world naming (`14` `MANUAL_REVIEW`, `43` `POLICY_PENDING`)

- **`MANUAL_REVIEW` (`14`):** `5_NamesStory.txt:213` (`Kuka` overlap with `realworld_policy_review`), `63_Sub.txt:34,43` (`Kuuka-san`/`Kuka-kun`), `KanonMagnificentRevengeEvent.txt:358,658` (`頭ナーナさん`/mimicry), `N81-9.txt:10` (`Not Ho-oh-chan, but Houou!`), `Ho-ouStories.txt:154` (`Ho-ou` chant), `SummerEmi.txt:262` (mixed `Kyouka-chan`/`Kyoka-chan`), `AlshatTemptationLastPart.txt:363` (mixed `Riri-chan`/`LILY-CHAN`), `AlshatTemptationPart2.txt:370` (`Wyrm Dragon`), `EndVisionBossesOpening.txt:238` & `(1).txt:197` (`Clear Yui`), `82_Sub.txt:85,89` (`Nefi\=Nera`).
- **`POLICY_PENDING` (`43`):** `20` `realworld_policy_review` (`5_NamesStory.txt`), `12` `斜` / `角野斜` → `Nana` (`11` rows), `5` narrative `Vikara` (`Event/62/` & `DjeetaWarloc_HS.txt`), `4` standalone `Nefi` (`3` rows), `2` `莉々` → `Riri` (`RiriV_Sum.txt:8`, `ValkyrieLily.txt:340`).

### Batch E — Metadata (`30` `METADATA_REVIEW`)

- `7` `Other/unit_names.txt` findings (`2` `alias_canonical_absent_review`, `5` `alias_primary_order_review`) + `23` non-mapping headings/comment (`2` `WyrmBDay.txt` + `21` supplemental headers/notes).

### Separate hygiene task (`1` `BLOCKED`)

- Standalone UTF-8 & newline repair for `Text/Event/98/98_GnPEvent.txt` line `33`.

---

## 9. Unresolved policy questions & remaining blockers

> **Historical status:** Approved Volume I Ballot F (PR #79, HEAD `4af262f4eebd67aee14e2514442676e01814815d`) subsequently establishes `莉々 = Riri`, `斜 = Nana`, `角野斜 = Nana Kadono`, `ネフィ = Nephi`, `ビカラ = Vikala`, `シェフィ = Sheffy`, `遠見空花 = Kuuka Tomi`, `リーザ・ヴェーダ = Liza Veda`, and the real-world naming rule. The `45` historical `POLICY_PENDING` records and the original questions and counts below remain unchanged. Later spelling authority does not authorize individual replacements. The `20` policy-derived name examples still require individual verification. The nine Liza Veda cross-references are not nine additional replacement spans.

1. **Real-world kanji and surname order (`POLICY_PENDING`, `34` items):** Confirm `20` `5_NamesStory.txt` given-name-first/macron candidates, whether `莉々` (`2`) → `Riri`, and whether real-world `斜` / `角野斜` (`12`) stays `Nana`/`Kadono Nana` or becomes `Naana`.
2. **Short/external-to-Vol-I spellings (`POLICY_PENDING`, `11` items):** Confirm standalone `ネフィ` → `Nephi` (`4` occurrences across `3` lines) and authorize Volume II/collab typo fixes for `Vikara` → `Vikala` (`6`) and `Shefy` → `Sheffy` (`1`).
3. **Near-duplicate file policy:** Confirm whether `Story/Seasonal/202608 5th Raid/EndVisionBossesOpening (1).txt` should be patched in lockstep with `EndVisionBossesOpening.txt` or separately deprecated.
4. **Historical encoding hygiene blocker:** At baseline `ecc69062ca9e1431f699cbdc4b51326fe12a5153`, `98_GnPEvent.txt` failed strict UTF-8 decoding at byte `4748`. That immutable historical result remains exit `2` and 1,828/1,829 Text files scanned. Any separately authorized repair and subsequent verification must target an explicitly pinned later commit (`--ref <verified-later-commit>`), report that revision's actual manifest and exit status, and retain the original Audit 01-D/01-E evidence unchanged. This checkpoint does not assert whether the encoding issue is present on current master.
5. **Authorization gate:** Maintainer and Independent Reviewer sign-off required before executing any correction PR.

---

## 10. Working-tree and `master` integrity verification

- Main repository `c:\[Gacha]\PriconneRe-TL` remained on branch `master` at `ecc69062ca9e1431f699cbdc4b51326fe12a5153`; pre-existing local user changes (`src/BepInEx/Translation/en/Text/Event/_02. Event Name.txt` and `src/BepInEx/Translation/en/Texture/Event/40/`) were left completely untouched.
- All Audit 01-E work ran read-only against pinned Git blobs in isolated worktrees (`..\priconne-audit-01d-docs`, `..\priconne-audit-01e-docs`) and external output directories (`..\priconne-audit-01d-report`, `..\priconne-audit-01e-report`).
