# Volume II — Kishi forms of address: legacy regex audit

Status: MAINTAINER APPROVED — Ballot D (14/14), 2026-12-14. Regex audit remains advisory; overall nickname census remains open. Baseline: ecc69062ca9e1431f699cbdc4b51326fe12a5153. Scope: audit of maintainer-provided legacy notes, not implementation. No mass replacement or active translation edits. The previously approved Ballot A choices Kishi-san, Kishi-kun and Naito-san remain authoritative. All 14 Ballot D choices below are approved by the maintainer; speaker attribution uncertainties remain independent of spelling approval.

## Canonical register — approved Ballot D and prior Ballot A

Paths relative to src/BepInEx/Translation/en/Text/. Counts are targeted JP-matched-line counts from individual complete files, not total corpus counts or guaranteed one-to-one alignments. English matching was case-insensitive with exact phrase boundaries and longest candidate first. Stutters, possessives, elongated spellings and omitted names may be missed; overlapping JP forms may contaminate counts. Speaker evidence from profile or named bond files is stronger than attribution from a mixed dialogue file, but structured speaker IDs remain to be verified.

| JP | Speaker / context | Approved canonical form | Evidence and historical alternatives |
|---|---|---|---|
| 騎士さん | Misora and others | Kishi-san (approved) | Earlier A2 literal: Knight-san 15, Mr. Knight 14; earlier A3 matched lines: Kishi-san 32 |
| 騎士きゅん | Nea | Kishi-kyun | Story/Character/Nea/Nea6StarBonds.txt:22,38; JP 59, Knight-kyun 52. Event/76/76_3.txt also Kishi-kun; Story/Seasonal/2025 birthday/NeaBDay.txt Kishi-kyun |
| 騎士くん / 騎士クン | Hiyori, Aira / Yui, Eris | Kishi-kun (approved) | Character/Hiyori.txt; Home Screen/Aira_HS.txt; earlier A2 literal: Kishi-kun 137, Knight-kun 6 |
| 騎士くーん / 騎士クーン | drawn-out call | Kishi-kuuun | Story/2_/Chapter_16.txt has both in a single JP=EN record; existing Kishi-kuuun; Event/71/71_Log18.txt Kishi-kun |
| 騎士殿 | Nephi Nela and others | Kishi-dono | Story/Character/NephyB/BNephyBonds.txt:16,18; JP pattern 51, Lord Knight 44 (pattern may include elongated 殿さん); Story/3_/Arc 3 Chapter 8/Episode 4 - The Beginning of the Meeting.txt Kishi-dono, Mr. Kishi-dono; Event/89/SummerAnemosSummerQualia.txt Lord Kishi |
| 騎士さーん / 騎士さ～ん | drawn-out call | Kishi-saaan | Story/Seasonal/Extra 6.5/E_6.5A_01.txt Kishi-saaan; Event/76/76_0a.txt Kishi-san; Story/Character/WurmW/WarmdracheWyrm.txt Knight-saaan |
| 騎士さま | Arachne, Aglaia | Kishi-sama | Story/Character/Arachne/ArachneStories.txt:29,45; JP 96, Kishi-sama 80; Story/Character/Aglalia/AglaiaBonds.txt Lord Knight |
| 騎士さ | Yukino | Kishi-sa | Story/Character/Yukino/YukinoStories.txt:12,16; JP 98, Kishi-sa 56 (short-form pattern excludes ん, ま, ー, ～, 〜) |
| 騎士氏 | Grace | Kishi-shi | Story/Character/Grace/GraceStories.txt:12,17; JP 46, Kishi-shi 47 (line counts not aligned); Event/97/VillainessEvent.txt Master Knight; Caravan/Caravan_Shop.txt Kishishi, Mr. Knight |
| 騎士様 | Violet and others | Kishi-sama | Home Screen/Violet_HS.txt noble knight; Story/Seasonal/2026 BirthDay/VioletBDay.txt Lord Knight |
| 騎士ちゃん | Naana | Kishi-chan | Story/Character/Naana/NanaBonds.txt:13,26; JP 40, Kishi-chan 34; Event/96/PeachCrushTournamentEventStory.txt Knight-chan |
| 騎士殿さん | speaker unresolved (legacy note: Mea?) | Kishi-dono-san | Event/87/LadyKanonSideEvent.txt:24,63, JP 5, Lord Kishi-san 5; Story/Character/Naana/NanaBonds.txt:18,25, JP 8, Lord Kishi-san 8; Story/Character/NephyB/BNephyBonds.txt:15,25, JP 16, Lord Knight-san 14, Knight-san 1. Preserve the approved double honorific. Also 騎士殿さ～ん |
| 騎士しゃん | Lului | Kishi-shan | Story/Character/Lului/LuluiBonds.txt:17,20; JP 45, Knight-shan 38; Event/91/DemonSnowStory.txt Kishi-shan; Event/97/97_event.txt Knight-san |
| 騎士公 | Satsuki | Little-Kishi | Home Screen/Satsuki_HS.txt:1,2, JP 11, Little-Kishi 9; Story/Character/Satsuki/SatsukiStories.txt:11,13, JP 25, Brat Knight 23 |
| 騎士公 | Gold Ship | Little-Kishi | Story/Character/GoldShip/Gold Ship Stories.txt:12, JP 1, Sir Knight 1; do not assume Satsuki's nuance applies |
| ナイトさん | Croce | Naito-san (approved) | Story/Character/Croce/Croce_04.txt; Story/Character/CroceA/ACroce.txt Knight-san; earlier A3 matched lines: Naito-san 29, Knight 7 |
| 騎士のひと | Anemone (legacy attribution); also found in Wurm bond file, speaker not confirmed there | Kishi-Person | Story/Character/Wurm/Wyrm.txt:148,354, JP 2, Kishi-Person 2; Story/3_/Substory XVIII.txt Kishi-Person; Story/3_/Arc 3 Chapter 16/Part3Epilogue.txt Knight guy; legacy Person-Kishi not verified |
| 騎士 | Lyrael and others when used as personal address | Kishi (contextual only) | Never convert generic knight, ranks, guilds or class names solely based on JP token |

Additional discoveries to log in future census, not approved here: モネ (Mone), モネちゃん (Mone-chan), ネラちゃん (Nella-chan in current patch; spelling pending), ほーちゃん (Ho-chan / Ho-oh-chan), なーちゃん (Na-chan), あーちゃん (A-chan), ポポじい (Grandpa Popo / Uncle Popo). See Naana/NanaBonds.txt:270,315; NephyB/BNephyBonds.txt:56,63; Arachne/ArachneStories.txt:29; Wurm/Wyrm.txt:148; Event/92/GreatDetectiveofPurgatory.txt. Verify exact speaker and target before canonization.

## Maintainer decision notes

- 騎士公 is Little-Kishi for both Satsuki and Gold Ship. This explicitly supersedes the suggested Kishi-kō and existing Brat Knight / Sir Knight forms for these speakers. Do not infer that other speakers necessarily share the same convention.
- 騎士殿さん is Kishi-dono-san even though the speaker identity is unresolved. Keep identity verification pending, not the approved spelling.
- 騎士くーん / 騎士クーン and 騎士さーん / 騎士さ～ん retain the approved expressive spellings Kishi-kuuun and Kishi-saaan.
- Bare 騎士 is Kishi only in confirmed personal address to the protagonist. Generic knight, ranks and organizations retain their contextual translations; the decision does not authorize global substitution.
- The approval covers glossary choices, not deployment of any regex or changes to live translation assets.

## Regex defects

Legacy regexes were tested with ECMAScript regex and replacement semantics on synthetic bilingual cases; the local editor / .NET / XUnity runtime was not tested. The examples below are synthetic regressions, not claims that those exact rows exist in the repository.

| Rule | Input | Actual unsafe output |
|---|---|---|
| san | 騎士さん、騎士団は？=Are the Knights here, Knight-san? | 騎士さん、騎士団は？=Are Kishi-san here, Knight-san? |
| san repeated | 騎士さん、騎士さん！=Knight-san, Knight-san! | 騎士さん、騎士さん！=Kishi-san, Knight-san! |
| short sa | 騎士さま！=Lord Knight! | 騎士さま！=Lord Kishi-sa! |
| dono | 騎士殿さん！=Lord Knight-san! | 騎士殿さん！=Kishi-dono-san! (accidental overlap, not intentional handling) |
| san partial suffix | 騎士さん！=Knight-sama! | 騎士さん！=Kishi-san-sama! |
| kyun | 騎士きゅん！=Knight-kyun! | unchanged; existing pattern only matches already canonical Kishi-kyun |
| bare | 騎士様！=Knight-sama! | 騎士様！=Kishia! |
| bare | 騎士の剣=The knight's sword | 騎士の剣=Kishi's sword |

The greedy JP groups and lazy EN prefix do not align source/target occurrences; repeated mentions, mixed speaker lines, escaped newlines and ordinary nouns defeat this approach. Optional plural s consumes grammar. Optional suffixes allow prefix matches. The bare rule's negative lookahead rejects whole records containing any excluded word, even if a valid personal address also occurs, and does not exclude all honorific variants. The arbitrary -.{3} consumes exactly three characters, not an honorific (e.g. -sam leaves a). Unrestricted .* can cross equals signs and match comments, metadata or regex rules. A regex on plain JP=EN data is not automatically an XUnity runtime rule.

## Recommended detection approach (not an executable replacement policy)

1. Parse literal records using the first unescaped equals separator according to actual file format. Skip comments, non-mapping lines, and r:/sr: regex entries. Preserve raw source, line endings and encoding. Treat literal \n as escaped dialogue separators, not physical lines.
2. Inventory exact JP forms longest-first; include elongation variants; count JP occurrences and candidate EN occurrences separately. Use explicit boundaries and reject short-prefix collisions. For 騎士さ, contextual verification is mandatory even after excluding longer forms.
3. Flag records for review. Multiple mentions, generic 騎士, mixed honorifics, pronouns, plurality, suffix or speaker ambiguity are manual-review cases. Do not automatically insert an address into a naturally pronominal English sentence without approval.
4. Only after approved mappings and context checks, replace the exact identified EN span, never the JP key. Re-run regression tests and inspect diff; no global replace on English words such as Knight, Lord, Master.
5. Bare 騎士 is manual review unless structured speaker/target evidence confirms personal address. No denylist alone can establish this.

Example audit-only JP token alternation (longest first; use on parsed JP side; not a replacement rule):
~~~regex
騎士殿(?:さん|さ[ー～〜]+ん)|騎士(?:く[ー～〜]+ん|ク[ー～〜]+ン|さ[ー～〜]+ん|のひと|きゅん|ちゃん|しゃん|さん|さま|くん|クン|様|殿|氏|公|さ(?![んンまマ様ー～〜]))|ナイトさん
~~~
Case-specific elongated forms and source aliases still require inventory; no bare 騎士 alternative in automatic detector.

## Damage percentage pattern (separate terminology issue)

Legacy (与ダメ|被ダメ)[+\＋-−－‐-‒–—―]\d+% is invalid in tested ECMAScript regex (descending range). Candidate correction:
~~~regex
(?:与ダメ|被ダメ)[-+＋−－‐‑‒–—―]\d+[%％]
~~~
Hyphen placed first to make it literal, fullwidth percent and nonbreaking hyphen included. If capture group 1 is consumed by existing replacement logic, retain (与ダメ|被ダメ) rather than noncapturing group. Decide ASCII versus Unicode digit scope in the actual regex engine. This is unrelated to nickname normalization and not deployed.

## Checkpoint boundary

All 14 Ballot D choices are approved; prior Ballot A decisions remain authoritative. Counts are partial; speaker attribution for 騎士殿さん remains unresolved, and incidental discoveries remain unapproved. No repository-wide scan. No active translations, workflows, assets or migration changes. Continue the census in independent small documentation PRs.
