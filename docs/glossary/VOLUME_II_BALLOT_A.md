# Volume II — Ballot A: Protagonist nicknames

Status: 12/12 maintainer-approved, 2026-12-14 checkpoint. Evidence baseline ecc69062ca9e1431f699cbdc4b51326fe12a5153. Documentation only.

| Speaker → Yuuki | Japanese | Canonical English | Historical variants / sample evidence |
|---|---|---|---|
| Kokkoro | 主さま | Aruji-sama | My Lord 160, Master 37, Lord 16 (A2 literal, generic terms may be unrelated); A3 paired 主さま/主様: My Lord 45 |
| Yui, Hiyori, Eris | 騎士くん / 騎士クン | Kishi-kun | Kishi-kun 137, Knight-kun 6 (A2 literal) |
| Tsumugi, Misora, Lind and others | 騎士さん | Kishi-san | Kishi-san 32 (A3 paired), Knight-san 15, Mr. Knight 14 (A2 literal) |
| Shizuru | 弟くん | Otouto-kun | Brother 14, Little Brother 2 (A3 paired) |
| Maho | 王子はん | Ouji-han | Prince 19 (A3 paired combined 王子はん/王子様/王子さま; not isolated 王子はん) |
| Kasumi | 助手くん | Assistant-kun | Assistant 1 (A3 paired) |
| Kyouka | へんたいふしんしゃさん | Hentai Fushinsha-san | Suspicious Creep 1 (A2 source row); Suspicious Pervert 1 (A2 literal, alignment unverified) |
| Suzuna | ヒデサイ | Hide-sai | Hide-sai 14 (A2 literal), Hidesai 1 (A3 paired) |
| Kuuka | ドSさん | Do-S-san | Mr. Sadist 7, Mr. Super-Sadist 3 (A2 literal) |
| Croce | ナイトさん | Naito-san | Naito-san 29, Knight 7 (A3 paired) |
| Kururu | ヒーローさん | Hero-san | Hero 4, Hero-san 3, Mr. Hero 1 (A3 paired) |
| Fubuki | ザコお兄さん | Loser Onii-san | Loser Onii-san 1, Sloppy Onii-saaan 1 (A3 related rows; not exact alignment) |

## Evidence scope and examples

A2 = 10 files: Story/2_/Chapter_1.txt to Chapter_8.txt, Story/Guildhouse_Story.txt, Character/5_NamesStory.txt, relative to src/BepInEx/Translation/en/Text/. 10,822 physical lines; 10,710 candidate mappings. Case-insensitive longest-match English literal counts. A3 = targeted sample of Arc_3_Chapter_1–4 and selected character profiles; counts reported on matching bilingual lines where noted. These methodologies differ; do not add them or interpret generic English terms as aligned occurrences.

Examples from earlier audit (physical lines): A2 Chapter_1.txt L6,17 (My Lord), L81 (Suspicious Creep); Chapter_4.txt L83,90 (Hide-sai), L136,137 (Knight-san); Chapter_6.txt L415,576 (Mr. Sadist). A3 Arc_3_Chapter_4.txt L1049,1108 (Kishi-san), L855 (Loser Onii-san); Arc_3_Chapter_3.txt L1449 (Assistant), L398,416 (Hero-san), L185,202 (Naito-san). Recheck original records before corrections. No complete speaker-ID map.

## Guardrails

Exact explicit spellings Aruji-sama, Otouto-kun and Ouji-han override default macron conventions. Preserve the distinction 騎士さん vs ナイトさん. Match JP context and identity before correcting generic English words (Master, Lord, Brother, Prince, Knight). Preserve expressive source variants and honorifics as defined in the other approved slices. No automatic replacements or deployment. Ballot D is separately recorded in PR #69. Overall nickname census remains incomplete.
