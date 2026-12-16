# Audit 02 — Glossary v2 Gap Inventory & Open Decisions Dossier

**Status:** `DRAFT / EVIDENCE-ONLY — ZERO DECISIONS LOCKED`  
**Date:** 2026-12-16  
**Baseline `master`:** `26676184eadaf5b64bf2014bc892a49a4bf9de56`  
**Canonical SSOT Inspected:** `docs/glossary/glossary.json` (`schema_version: 2`, blob SHA `134f72bbad1d9acf69c00c4e103ab26bd61c330a`)

> **Governance boundary:** This document is a read-only evidence dossier prepared for independent peer research (e.g., ChatGPT) and owner review prior to any further edits to `docs/glossary/glossary.json` or `src/BepInEx/Translation/en/Text/`. **No naming, spelling, attribution, or guardrail choice is decided or authorized by this PR.** Zero modifications are made to `docs/glossary/glossary.json` or translation files.

---

## 1. Closed PR & Consolidation Chronology (`#63`–`#89`)

All PRs `#63`–`#89` were opened, commented on, and merged/closed under the repository owner account (`ImaterialC`). Cross-checking PR metadata, comments, diffs, and pre-deletion `VOLUME_*.md` files at commit `15bf189b2a8d1e0d64654a67168acf165b4fe347` confirms that **all approved Ballot A–F decisions landed in `docs/glossary/glossary.json`**, while several historical `avoid` variants, false-positive guardrails, unresolved attributions, and explicitly deferred items remained outside the v2 consolidation.

| Timestamp (UTC) | PR(s) | State | Key Record / Provenance |
|---|---|---|---|
| 2026-12-11 23:54 | `#63` | Closed (unmerged) | Superseded by merged PR `#64` (Name textures + `2_Voice Actress.txt`). |
| 2026-12-13 20:21 | `#65`–`#67` | Merged | Removed legacy workflows and `GEMINI.md` (which referenced retired `.agent/glossary/*.json`). |
| 2026-12-13 22:15 – 2026-12-14 03:33 (merged 2026-12-14 21:47–21:49) | `#68`–`#77`, `#79` | Merged | Volume I & II Ballots A–F (`#68`–`#73`, `#79`) and Audits 01-A–D (`#74`–`#77`). All ballots explicitly noted that the overall nickname census remained open/incomplete. |
| 2026-12-14 04:15 – 12:32 | `#80`–`#82` | Merged | Corrections 01-A (7), 01-B (37), and 01-C1 Naana (517). `#82` explicitly deferred `M-01` and `L-01` (`ダーダ`). |
| 2026-12-14 21:47 | `#83`, `#85` | Merged | `#83` Correction 01-C2 Liza (251) explicitly deferred 17 `リザ公` occurrences and 7 `Risa`/`Riza` occurrences. `#85` merged CI repairs into open Draft PR `#84`. |
| 2026-12-15 05:14–05:15 | `#86`, `#87`, `#88`, `#78` | Merged | `#86` applied R1–R3 audit notes to `#78`; `#88` (01-C3, 430) and `#87` (01-C4, 179) completed Batch C (609); `#78` (Audit 01-E) closed the Audit 01 phase. |
| 2026-12-15 23:08–23:11 | `#89` | Merged (0 PR comments, 0 review threads) | Consolidated `docs/glossary/glossary.json` (`schema_version: 2`: 49 `characters.exceptions`, 73 `nicknames_and_titles`, 25 `character_voices`, 62 `variants`, 26 `guilds`, 15 `terms`) and deleted 7 `VOLUME_*.md` files + 2 `tools/audit/*` files. |

*(PR `#84` remains an Open Draft for CI translation validation; earlier PRs `#1`–`#54` are 2023–2025 community translation/atlas patches.)*

---

## 2. Open Terminology, Address, & Attribution Items (Live Corpus Evidence)

All file counts below come from GitHub code search scoped to `src/BepInEx/Translation/en/Text/` on `master` (`26676184`). **Every item below is OPEN / UNDECIDED.**

### Item 01 — `リザ公` (Satsuki → Liza) & `グレ公` (Satsuki → Grace)
- **Live corpus hits:**
  - `リザ公`: **12 files** (17 occurrences deferred in PR `#83`). Rendered as **`Duchess Lisa`** in 9 files (`Arc3Chapter12Part1.txt`, `AlshatTemptationFirstPart.txt`, `EndVisionCharacterDialogue.txt`, `DemonSnowStory.txt`, `SatsukiStories.txt`, `ErosionOfJusticeP2.txt`, `A3Ch13Chapters1-3Substory.txt`, `EndVisionBossesOpening.txt`, `EndVisionBossesOpening (1).txt`) and as bare **`Liza`** in 3 files (`Raid5th.txt`, `Arc 3 Chapter 10/Episode 2`, `Arc 3 Chapter 10/Episode 3`).
  - `グレ公`: **9 files**. Rendered as **`Duchess Gre`** (and `Duchess Grace` in `Arc3Chapter12Part1.txt`) in 8 files (`ReAlize4to6.txt`, `Arc3Chapter12Part1.txt`, `Arc3Chapter12Part2.txt`, `DemonSnowPV.txt`, `DemonSnowStory.txt`, `SatsukiStories.txt`, `ErosionOfJusticeP2.txt`, `A3Ch13Chapters1-3Substory.txt`) and as **`Grace`** in `Event/91/91_preview.txt`.
- **Linguistic / lore context:** Satsuki speaks in rough *Edokko* / delinquent register (`俺`, `手前ェ`, `～ぜ`). The suffix `～公` (`-kō`) is rough/familiar slang (as in `先公`, `ポリ公`), **not** a noble title ("Duchess"). For Yuuki (`騎士公`), PR `#69` locked **`Little-Kishi`** (avoiding `Brat Knight` and `Kishi-kō`), whereas Liza and Grace are Satsuki's peers in Gio Nivlhel rather than juniors.
- **Open options to research & evaluate:**
  - Option A: Plain **`Liza`** / **`Grace`** (or **`Gre`**), adding `Duchess Lisa` and `Duchess Gre` / `Duchess Grace` to `avoid`.
  - Option B: **`Little-Liza`** / **`Little-Gre`** (parallel to `Little-Kishi`).
  - Option C: **`Liza-kou`** / **`Gre-kou`** (preserves rough JP suffix; note `Kishi-kō` is currently in `avoid` for `騎士公`).
  - Option D: Other colloquial English nickname/suffix reflecting Satsuki's rough peer register.

### Item 02 — `馬ボーン` (Kanon → Yuuki)
- **Live corpus hits:** **17 files**, split across 5 inconsistent renderings:
  - **`Lowborn`** (6 files: `Kanon.txt`, `KanonMagnificentRevengeEvent.txt`, `LadyKanonSideEvent.txt`, `GreatDetectiveofPurgatory.txt`, `EndVisionPhase23ErisKanon.txt`, `EndVisionCharacterDialogue.txt`).
  - **`Horse Bone` / `Horsebone` / `Horse-borne`** (4 files: `Title.txt` `終身名誉馬ボーン=Lifetime Honorary Horse Bone`, `Raid5th.txt`, `N80-9.txt`, `Medusa/Episode 3 - Trust Eye.txt`).
  - **`Slave-born`** (2 files: `NewYearGeoGehennaEvent.txt`, `Arc 3 Chapter 9/Episode 7-10.txt`).
  - **`nobody` / `bonehead nobody`** (3 files: `Arc 3 Chapter 6/Episode 1–2`, `Arc 3 Chapter 7/Episode 1 & 3`).
  - Omitted / rendered as `you` (`Kanon_HS.txt`).
- **Linguistic / lore context:** Coined in `Arc 3 Chapter 6/Episode 1 - The Feast of Geo-Gehenna.txt`: `アナタなど騎士どころか、そのお馬！ いえ馬ボーンがせいぜいですわ！` — a fake-ojou-sama katakana pun on the idiom **`馬の骨` (*uma no hone*)** ("someone of unknown/low origin, a nobody"), replacing `骨` with English katakana `ボーン` ("bone"). `Story/Quest/N80-9.txt` also makes an explicit horse pun (`人のこと馬扱いするんじゃありませんでしてよ！ それはあたくしじゃなくて馬ボーンのほう`).
- **Open options to research & evaluate:**
  - Option A: **`Lowborn`** (matches majority of recent Kanon events/bonds and conveys *uma no hone*; requires contextual handling on the 2 literal horse-pun lines).
  - Option B: **`Horse Bone`** / **`Horsebone`** (preserves the literal pun in `Ch 6 Ep 1`, `N80-9.txt`, and `Title.txt`).
  - Option C: Other equivalent preserving both noble disdain and pun/register.

### Item 03 — `騎士殿さん` Speaker Attribution & Elongated `騎士殿さ～ん`
- **Live corpus hits:** `騎士殿さ` matches **7 files** (`LadyKanonSideEvent.txt`, `NanaBonds.txt`, `BNephyBonds.txt`, `Kanon.txt`, `LittleGuidanceSecondHalf.txt`, `KanonMagnificentRevengeEvent.txt`, `NewYearGeoGehennaEvent.txt`).
- **Evidence for speaker identity (PR `#69` previously listed `"unresolved / legacy note: Mea?"`):**
  - `BNephyBonds.txt`: Nephi Nela explicitly addresses the speaker of `騎士殿さん` by name: `……己が側仕えの職分を放擲せんなどとは思い及んでおるまいな？ ミーアや？` (*"...abandoning your role as my attendant, Mia?"*).
  - `NewYearGeoGehennaEvent.txt`: The speaker introduces herself as `ミーアと申します～` (*"My name is Mia"*) and uses `騎士殿さん` in the same conversation (currently mistranslated as `"the already present knights of NIGHTMARE"`).
- **Elongated form:** `Event/87/LadyKanonSideEvent.txt` contains `ああ、騎士殿さ～ん` (currently `Ah, Lord Kishi-san`). `騎士殿` already lists `騎士殿さーん` / `騎士殿さ～ん` / `騎士殿さ〜ん` in `jp_exclude`, while `騎士殿さん` does not include them in `aliases_jp`.
- **Open questions to verify & decide:**
  - Confirm `speaker: "Mia (ミーア)"` (and check whether any other character ever uses `騎士殿さん`).
  - Decide whether `騎士殿さ～ん` / `さーん` / `さ〜ん` should be added to `aliases_jp` of `騎士殿さん` (`Kishi-dono-san`) OR given a separate elongated entry **`Kishi-dono-saaan`** (parallel to `Kishi-saaan` / `Kishi-kuuun`).

### Item 04 — `ポポじいさん` & `ポポおじいさん` (Popo, Gio Teogonia)
- **Live corpus hits:**
  - `ポポじいさん`: **11 files** (split between `Grandpa Popo`, `Uncle Popo`, and `Old man Popo`).
  - `ポポおじいさん`: **27 files** (split ~50/50 between `Grandpa Popo` and `Uncle Popo`, even alternating within the same file such as `SubmarineCroce.txt`).
- **Linguistic / lore context:** Popo is an elderly mad-scientist/engineer (`ワシ` / `～じゃ`) who maintains Croce. `ポポじい` was already locked in Ballot E (PR `#73`) as **`Grandpa Popo`** (excluding `ポポじいさん` and avoiding `Uncle Popo` / `Gramps Popo`). Both `じいさん` and `おじいさん` mean "grandfather / old man" (not `おじさん` = uncle).
- **Open options to research & evaluate:**
  - Option A: Add `ポポじいさん` and `ポポおじいさん` as canonical **`Grandpa Popo`** (with `Uncle Popo`, `Old man Popo`, `Popo grandpa` in `avoid`, and remove the split gap).
  - Option B: Keep `ポポじいさん` / `ポポおじいさん` distinct from `ポポじい` with a different English register.

### Item 05 — `おじちゃん` (Iroha → Yuuki)
- **Live corpus hits:** **14 files** total — 13 files are Iroha addressing Yuuki (12 files consistently use **`Uncle`**, 1 file `Story/Alces Atelier/SynthesisDaily.txt` uses **`mister` / `Mister`**); 1 file (`Kokkoro_Ranger_Bond_Story.txt`) is an unrelated NPC child referring to thugs.
- **Lore context:** In `Event/79/AlkesFirstEvent.txt`, Iroha explicitly explains the joke: `だってソノおばちゃんとケッコンしたら、おにーちゃん、イロハのおじちゃんでしょ～？` (*"If you marry Aunt Sono, then Onii-chan becomes Iroha's Uncle, right?"*).
- **Open options to research & evaluate:**
  - Option A: Add scoped `context_only: true` entry `おじちゃん` → **`Uncle`** (`speaker: "Iroha"`, `target: "Yuuki"`, `avoid: ["Mister"]` in Iroha context only).
  - Option B: Keep advisory-only or exclude from glossary due to generic NPC overlap.

### Item 06 — `ダーリン` (Louise Marie → Yuuki)
- **Live corpus hits:** **31 files** total — ~16 files are Louise Marie addressing Yuuki (consistently **`Darling`** across `LouiseMarieStories`, `SummerLMStories`, `LouiseMarie_HS`, `LM_Sum`, `AlcesTwilight*`, `UntouchableIsland*`, `79_Sub`, `86_Event`, `100_Event`, `PickYour PrincessScenes`, `EndVision*`); remaining hits are generic NPC couples ("Honey / Darling") and Nea's UB `スライミィダーリン♡ = Slimy Darling♡`.
- **Open options to research & evaluate:**
  - Option A: Add scoped `context_only: true`, `enforce: "advisory"` entry `ダーリン` → **`Darling`** (`speaker: "Louise Marie"`, `target: "Yuuki"`).
  - Option B: Track only under Louise Marie's future `character_voices` profile rather than `nicknames_and_titles`.

### Item 07 — `ハイパームダ毛ワニ` (Fubuki → Mad Joe)
- **Live corpus hits:** **1 file** (`Event/80/80_Boss.txt`): `おーい、そこのムダ毛ワニ、改めハイパームダ毛ワニ～！` = `Hey there, useless crocodile, or rather hyper-useless crocodile~!`.
- **Lore context:** Base `ムダ毛ワニ` was already approved in PR `#68` as **`Scruffy Croc`** (because `ムダ毛` means unwanted hair, referring to Mad Joe's crest, not `無駄` = useless).
- **Open options to research & evaluate:**
  - Option A: Approve **`Hyper Scruffy Croc`** (`avoid`: `Hyper-useless Crocodile`) for consistency with `Scruffy Croc`.
  - Option B: Leave unapproved / manual-review only.

### Item 08 — `ペコさん` & `ペコちゃん` (→ Pecorine)
- **Live corpus hits:**
  - `ペコさん`: **47 files** (Yuuki player prompts, Hiyori, Miho GuP). Split across `Peco-san` (dominant in Arc 3 & recent events), `Peco` (common in Arc 2 `Chapter_1`–`16` and `MihoGnP_HS.txt`), and `Pecorine`.
  - `ペコちゃん`: **6 files** (Nea, Naana). Rendered `Peco-chan` in 5 files (`Arc3_Chapter5`, `A3Ch13Chapters1-3Substory`, `Collab Anv6.5`, `NanaBonds`, `Episode 5 - Tears`) and `Peco` in `Chapter_14.txt`.
- **Provenance:** PR `#72` (Ballot B) noted *"Preserve Peco-san / Peco-chan as distinct honorific forms"*, currently stored only as a prose note on `ペコ`.
- **Open options to research & evaluate:**
  - Option A: Promote `ペコさん` (`Peco-san`) and `ペコちゃん` (`Peco-chan`) to explicit entries (and add both to `ペコ`'s `jp_exclude`).
  - Option B: Keep governed by the general honorific policy and prose note on `ペコ`.

### Item 09 — `ショーグン` (Ninon → Yuuki) & Generic Second-Person Terms (`眷属`, `少年`, `汝`)
- **Live corpus hits:**
  - `ショーグン` (**29 files**): Consistently **`Shogun`** for Ninon → Yuuki; also appears in event title `ショーグン道中記` (*Shogun Chronicles*) and roleplay `ショーグン様` (*Lord Shogun* in `NYMonikaStories.txt`).
  - `眷属` (**38 files**): Used by Illya (`my familiar` / `my kin` / `servant`), Vampy (GBF canon **`Bloodkin`**), Medusa (`familiar` / `retinue`), and general lore (`Spawn` / `kin`). **0 occurrences** of romanized `"Kenzoku"`.
  - `少年` (**110 files**): Used by Labyrista, Jun, Creditta, Christina, and NPCs (`Boy` / `boy` / `young man`, `少年１=Kid 1`). **0 occurrences** of `"Shounen"`.
  - `汝` (**34 files**): Predominantly used by Nephi Nela toward multiple characters and in spell incantations (`you` / `thy` / `thee`). **0 occurrences** of `"Nanji"`.
- **Open questions to verify & decide:**
  - Whether to add `ショーグン` → `Shogun` to `nicknames_and_titles` (with `jp_exclude: ["ショーグン様", "ショーグン道中記"]`).
  - Whether to keep `眷属`, `少年`, `汝` out of `nicknames_and_titles` and clarify `calls_yuuki` wording inside `character_voices` for Illya, Christina, and Anna so translators do not literally romanize them as `Kenzoku` / `Shounen` / `Nanji`.

### Item 10 — `Risa` / `Riza` Deferred Liza Variants (PR `#83`)
- **Live corpus hits:**
  - `Risa` on JP `リーザ`: **2 files** (`Event/102/102_pv.txt`, `Story/Seasonal/202608 5th Raid/Raid5th.txt`). Other 12 search hits are `Arisa`, `Brisa Valley`, and voice actress `種田梨沙=Risa Taneda` (no JP `リーザ`).
  - `Riza` on JP `リーザ`: **2 files** (`Story/Character/Liza/Liza_Sum.txt` ×4, `Story/Quest/N76-10.txt` ×1). Other 64 search hits are `Kariza` / `Cariza` / `Onigiriza` (safe under word-boundary matching).
- **Open question:** Whether to add `Risa` and `Riza` to `avoid` on `リーザ` (`Liza`).

### Item 11 — Additional Corpus Findings Surfaced During Audit
- **Hiragana brother calls (PR-independent live observation from peer audit):**
  - Mimi (`おにいちゃん`, e.g., `53_Login.txt`, `MMK_HS.txt`, `Happy Team M.I.C. Event.txt`) currently alternates between `Onii-chan` and `big brother`.
  - Misogi (`にいちゃん`, e.g., `Misogi_HS.txt`, `MisogiH_HS.txt`, `Raid5th.txt`, `GuildHouse/Other.txt`) alternates between `Nii-chan`, `Big Bro`, and `Bro`.
- **Other unresolved items noted in closed PRs:**
  - `お兄ちゃん` kinship row currently lacks `target: "Yuuki"` and does not list all speakers.
  - `ペコリーヌ` `calls_yuuki` in `character_voices` mentions `Kishi-kun / Yuuki-kun` without a stored JP key for `{playername}くん` / `ユウキくん`.
  - `ソノおばちゃん` / `おばちゃん` (Iroha → Sono in `AlkesFirstEvent.txt` and `IrohaStories.txt`).
  - `"Die"` unverified discovery lead from PR `#68`.
  - `M-01` (`GreatDetectiveofPurgatory.txt:377`, `Naana_HS.txt:18,22`) and `L-01` (`Happy Team M.I.C. Event.txt:114` `ダーダ / N-Nana`) deferred in PR `#82`.
  - `与ダメ` / `被ダメ` percentage regex defect documented in PR `#69`.

---

## 3. Omitted `avoid` Variants, Guardrails, & Notes from Closed PRs (`#68`–`#78`)

Items previously recorded in retired `VOLUME_*.md` or `docs/audits/AUDIT_01_*` that were not carried over during PR `#89` consolidation (all open for confirmation before editing `glossary.json`):

| Area | Item / Missing Field | Provenance |
|---|---|---|
| `avoid` gaps | `騎士公`: `Sir Knight` (Gold Ship historical form) | PR `#69` |
| `avoid` gaps | `ポポじい`: `Pops` | PR `#73` |
| `avoid` gaps | `リマリマ`: `Lima-Lima` | PR `#68` |
| `avoid` gaps | `アユアユ`: `Ayuu Ayuu`, `Ayu ayuu` | PR `#68` |
| `avoid` gaps | `ルイちゃん`: `Rui`, `Louie` (excluding `Lou`/`Louise` to avoid collision) | PR `#68` |
| `avoid` gaps | `金色の疾風`: `golden gust of wind` | PR `#73` |
| `avoid` gaps | `ムダ毛ワニ`: `Hyper-useless Crocodile` (if not split into separate `ハイパームダ毛ワニ` entry) | PR `#68` |
| False-positive guardrails | `ティア`: `jp_exclude` for skill/equipment `Tear` (`ドラゴンズティアー`, `ドラゴンズティア`, `フリージングティア` — 3 FPs) | PR `#77`–`#78` |
| False-positive guardrails | `ネビア`: compound-line protection for `ナビ妖精` (`Navi Fairy` — 1 FP) | PR `#77`–`#78` |
| False-positive guardrails | `ルルィ`: lore incantation protection for `るるいえ` (`R'lyeh` — 2 occurrences) | PR `#74`, `#77`–`#78` |
| False-positive guardrails | `ホウオウ`: intentional chant/joke protection (`N81-9.txt:10`, `Ho-ouStories.txt:154`) | PR `#78` |
| Collision / contract notes | `マナ` (`Mana`) vs real-world `千里真那` (`Mana Senri`); `Other/unit_names.txt` search-alias compatibility contract (keep legacy aliases `Karyl`, `Kyoka`, `Kuka`, `Navi`, `Wyrm`, `Rurui`) | PR `#74`, `#78` |
| Formatting inconsistency | Duo entries: `standard_defaults` uses fullwidth `＆` without spaces (`アキノ＆サレン` → `Akino&Saren`) vs `variants` using ASCII `&` with spaces (`アキノ&サレン` → `Akino & Saren`) | `glossary.json` (PR `#89`) |
| Dropped attribution notes | `騎士のひと`: Wurm bond-file occurrence speaker unconfirmed; `オニギリちゃん`: mascot target identity pending; `騎士くーん` / `騎士さーん`: speakers unattributed | PR `#69`, `#72` |

---

## 4. Policy-Derived Real-World Names Pending Individual Verification (PR `#70`, `#74`, `#78`, `#79`)

Ballot F (PR `#79`) approved the general real-world naming policy (*given-name-first with macrons where applicable, subject to explicit exceptions*) while explicitly requiring **per-name verification** before adding structured entries or authorizing replacements. Four entries (`空花`, `遠見空花`, `斜`, `角野斜`, plus `莉々`) are already structured in `glossary.json`; the remaining 20 policy-derived candidates from `Text/Character/5_NamesStory.txt` (baseline `ecc69062`) are still open:

| JP | Audit Baseline EN (`5_NamesStory.txt`) | Policy-Derived Candidate | Scope / Notes |
|---|---|---|---|
| `棗こころ` | `Kokoro Natsume` | `Kokoro Natsume` | Already given-name-first; currently only in `コッコロ` notes |
| `百地希留耶` | `Momochi Kiruya` | `Kiruya Momochi` | Currently only in `キャル` notes |
| `阿賀斗紫布菜` | `Agato Shifuna` | `Shifuna Agato` | Full name |
| `草野優衣` | `Kusano Yui` | `Yui Kusano` | Full name |
| `春咲ひより` | `Harusaki Hiyori` | `Hiyori Harusaki` | Full name |
| `春咲` | `Harusaki Hiyori` | `Harusaki` | Surname-only; do not expand |
| `士条怜` | `Shijo Rei` | `Rei Shijō` | Full name (macron check) |
| `士条` | `Shijo` | `Shijō` | Surname-only; do not expand |
| `模索路晶` | `Mosakuji Akira` | `Akira Mosakuji` | Full name (`non_playable_units` `906802` is `Akira`) |
| `氷川鏡華` | `Hikawa Kyouka` | `Kyouka Hikawa` | Preserves locked `Kyouka` |
| `北条綾音` | `Hōjō Ayane` | `Ayane Hōjō` | Full name |
| `藤堂秋乃` | `Tōdō Akino` | `Akino Tōdō` | Full name |
| `大神美冬` | `Ōgami Mifuyu` | `Mifuyu Ōgami` | Full name |
| `真行寺由仁` | `Shinyōji Yuni` | `Yuni Shinyōji` | Note: correct kanji in repo is `真行寺由仁` |
| `黒江花子` | `Kuroe Hanako` | `Hanako Kuroe` | Full name |
| `遠野帆稀` | `Tōno Homare` | `Homare Tōno` | Full name |
| `鬼道 嘉夜` | `Kidou Kaya` | `Kaya Kidō` | Full name (note space in JP key at `5_NamesStory.txt:245`) |
| `鬼道` | `Kidou` | `Kidō` | Surname-only; do not expand |
| `千里真那` | `Senri Mana` | `Mana Senri` | Currently only in `カイザーインサイト` notes |
| `現士見似々花` | `Utsushimi Neneka` | `Neneka Utsushimi` | Full name |

**Additional unreviewed leads from Audit 01-A / 01-E (do not invent spellings without verification):** `喜屋武香織` (`5_NamesStory.txt:144`), `阿賀斗善` (`:255`), `鬼道大吾` (`:305`), `式場` (`Shikiba`, heading only), and `ユースティアナ` (`Eustiana`, currently in `ペコリーヌ` notes only).

---

## 5. Review & Decision Gate

- **No decisions are locked in this Draft PR.**
- **Do NOT merge** until independent research (ChatGPT / peer review) and explicit owner sign-off finalize which items are approved, modified, or deferred.
- Any subsequent PR editing `docs/glossary/glossary.json` must pass `py -3.12 -m mimi --json validate-glossary` (`ok: true`, zero missing playable units/variants/guilds) and `.agent/scripts/glossary_checker.py` prior to merge.
