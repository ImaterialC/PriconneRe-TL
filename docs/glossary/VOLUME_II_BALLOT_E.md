# Volume II — Ballot E: residual nickname decisions

Status: MAINTAINER APPROVED — Ballot E (14/14), 2026-12-14. Evidence baseline ecc69062ca9e1431f699cbdc4b51326fe12a5153. All 14 spelling decisions below are canonical; no live translation changes. Overall census remains open.

## Approved canonical register (14)

Counts are selected English phrase matches, case-insensitive and longest candidate first, on JP-matched records in targeted complete files. Not total corpus counts, not unique strings, not necessarily aligned occurrence-by-occurrence. Duplicated dialogue across files, stutters, possessives, suffixes, omitted names and multiple mentions affect interpretation. Counts can exceed JP occurrence counts. A zero candidate means not observed in these samples, not proven absent globally. Paths relative to src/BepInEx/Translation/en/Text/.

| Target / speaker | Japanese | Approved canonical form | Historical observed variants | Evidence examples |
|---|---|---|---|---|
| Anemone | モネ | Mone | Mone 6 | Story/3_/Arc 3 Chapter 7/Episode 3 - Kanon's Rebellion.txt:26,46; Story/Character/QuriaV/ValklearBonds.txt:193 |
| Anemone | モネちゃん | Mone-chan | Mone-chan 10 | Story/Character/QuriaV/ValklearBonds.txt:101,121; Story/Character/Naana/NanaBonds.txt:270,315 |
| Nephi Nela | ネラちゃん | Nella-chan | Nella-chan 4; Nela-chan 3 | Event/92/GreatDetectiveofPurgatory.txt:56,60; Story/3_/Arc 3 Chapter 7/Episode 3 - Kanon's Rebellion.txt:16,48 |
| Ho-oh | ほーちゃん | Ho-chan | Ho-chan 50; Ho-oh-chan 3 | Event/92/GreatDetectiveofPurgatory.txt:183,269,946; Story/Character/Naana/NanaBonds.txt:61,159; Story/Character/Ho-ou/Ho-ouStories.txt:327 (explicit permission) |
| Chieru | ちえるん | Chierun | Chierun 4; Cheeru 2; Chieru 1 (same-line full name may inflate count) | Story/Seasonal/2025 birthday/ChieruBDay.txt:5,9; Home Screen/ChieruSF_HS.txt:7,8; Home Screen/ChieruW_HS.txt:2,11 |
| Popo | ポポじい | Grandpa Popo | Uncle Popo 14; Gramps Popo 5; Grandpa Popo 3; Pops 3 | Story/Character/Wurm/Wyrm.txt:48,117; Event/85/GiganticCroceEvent.txt:304,355; Story/3_/Substory XVIII.txt:8,34; Story/Character/ChroceS/SubmarineCroce.txt:191,201 |
| Anna | 歩く竜巻 | Living Storm | Living Storm 2; Walking tornadoes 2 | Album/Glossary.txt:27; Event/63/63_Sub.txt:301,312; Story/2_/Chapter_2.txt:585 |
| Chloe | 金色の疾風 | Golden Gale | Golden Gale 3; golden gust of wind 1 (same-line descriptive mention) | Event/37/37_5.txt:97,99,101 |
| Sister Maria | 鋼の聖女 | Steel Saint | Steel Saint 7 | Event/37/37_0.txt:184,197; 37_5.txt:46,150; 37_7.txt:155,208; Story/Character/Yuni Fes/FES Yuni Stories.txt:282 |
| Sono | 水流のレビアタン | Leviathan of the Water Current | same 1 | Event/86/AlcesTwilightEvent.txt:584–585 |
| Yuni → Nozomi (deliberate misnaming) | ゾゾミノンノ君 | Zozominonno-kun | same 1 | Story/2_/MirokuRaid.txt:947 |
| Lou (Manaria), double honorific | ルゥちゃんさん | Lou-chan-san | same 1 | Story/3_/Arc 3 Chapter 9/Episode 6-1 A fierce battle My manipulated friends.txt:62 |
| Arachne → Naana | なーちゃん | Na-chan | Na-chan 24; Naa-chan 1 | Event/92/GreatDetectiveofPurgatory.txt:26,36; Story/Character/Arachne/ArachneStories.txt:29,99; Event/79/79_Last.txt:22 |
| Naana → Arachne | あーちゃん | A-chan | A-chan 73; Aa-chan 3 | Event/92/GreatDetectiveofPurgatory.txt:27,232–234,737; Event/79/79_Last.txt:13,17 |

## Context and decision notes

- Event/92/GreatDetectiveofPurgatory.txt:26–36 verifies the mutual referents Naana and Arachne; 232–234 explicitly explains Naana creating A-chan from Arachne. Arachne refers to the alias herself at 737. Do not generalize unrelated あーちゃん or なーちゃん across characters.
- Nella-chan is an explicit maintainer-approved nickname exception, superseding the earlier Nela-chan recommendation. The canonical full name remains Nephi Nela; do not change it to Nephi Nella. Ho-chan is explicitly used when Ho-oh offers permission to use the nickname.
- Mone count excludes the full name アネモネ and longer モネちゃん; do not replace substrings of the full name. Mone-chan remains a separate form.
- ポポじい and ポポじいさん are separate JP forms. The sample excludes the longer suffix; Grandpa Popo is approved for ポポじい; Uncle Popo, Gramps Popo and Pops remain historical variants, not approved alternatives.
- Living Storm is attested in the game's glossary text; Golden Gale is explicitly identified as a title. Preserve Zozominonno-kun as deliberate comedic misnaming, not a typo. Do not force it to Nozomin.
- Lou-chan-san retains the layered source honorific, and refers to Lou (Manaria), not Louise Marie.
- Speaker IDs are not verified from structured datamine; contextual attributions are supported by source dialogue but not exhaustive.

## Reproducible sample boundary

Primary sample: Story/Character/Naana/NanaBonds.txt; Event/92/GreatDetectiveofPurgatory.txt; Story/Character/Arachne/ArachneStories.txt; Event/79/79_Last.txt; Story/3_/Arc 3 Chapter 7/Episode 3 - Kanon's Rebellion.txt; Story/Character/Ho-ou/Ho-ouStories.txt; Story/Seasonal/2025 birthday/ChieruBDay.txt; Home Screen/ChieruSF_HS.txt; Home Screen/ChieruW_HS.txt; Story/Character/Wurm/Wyrm.txt; Event/85/GiganticCroceEvent.txt; Story/Character/QuriaV/ValklearBonds.txt.
Additional targeted evidence: Story/3_/Substory XVIII.txt; Story/Character/ChroceS/SubmarineCroce.txt; Album/Glossary.txt; Event/63/63_Sub.txt; Event/37/37_0.txt,37_5.txt,37_7.txt; Story/Character/Yuni Fes/FES Yuni Stories.txt; Event/86/AlcesTwilightEvent.txt; Story/2_/MirokuRaid.txt,Chapter_2.txt; Story/3_/Arc 3 Chapter 9/Episode 6-1 A fierce battle My manipulated friends.txt. Not all patterns counted in every additional file; the evidence per candidate defines the targeted scope. No whole-corpus replacement.

## Next checkpoint

All 14 maintainer decisions are recorded in this PR. Next, run read-only baseline audit on approved mappings only, with stable baseline, exact file/line evidence, source-key preservation, contextual/manual-review categories and no changes to translations before correction approval. Existing A–D decisions remain valid; new discoveries can continue independently. No API costs, workflows or new applications required.
