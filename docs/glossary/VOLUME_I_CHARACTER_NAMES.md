# Localization Master Glossary — Volume I: Character names

Status: maintainer-approved named exceptions and naming policy, recorded 2026-12-14. Evidence baseline: ecc69062ca9e1431f699cbdc4b51326fe12a5153. Documentation checkpoint only; not a complete character inventory and not a translation patch.

## Explicit spelling decisions

| Japanese | Canonical English | Other forms / audit notes |
|---|---|---|
| キャル | Kyaru | Karyl (Global) |
| クウカ | Kuuka | Kuka |
| キョウカ | Kyouka | Kyoka |
| クリア | Quria | Clear |
| リリ | Riri | Lily |
| ヴルム | Wurm | Wyrm |
| ルルィ | Lului | R'lyeh, Rurui |
| カノン | Kanon | Canon |
| クルル | Kururu | Cleuru |
| ティア | Tia | Tear |
| ネビア | Nebbia | Nebia |
| イリヤ | Illya | |
| ネフィ＝ネラ | Nephi Nela | |
| ホウオウ | Ho-oh | |
| ルゥ | Lou | |
| ナーナ | Naana | Nana |
| エリカ | Erika | |
| エミィ | Emi | |
| エウロス | Euros | |
| リーザ・フレイヤ | Liza Freyja | |
| リュウジ | Ryuuji | |
| 空花 | Kuuka | Real-world given name; do not expand to full name |

## Naming policy

- Official Global spelling is the default for a character without a maintainer-approved exception. Collab names follow the original franchise unless explicitly overridden.
- Explicit maintainer spellings take precedence, including long-vowel spellings Kuuka, Kyouka, Ryuuji. Do not apply a macron conversion to these exceptions.
- Real-world full names use given name first, with macrons for standard romanization where applicable, subject to explicit canonical spellings.
- 遠見空花 was previously recorded as Tomi Kuuka. Applying the later given-name-first rule yields Kuuka Tomi. This is a policy-derived interpretation, not a separately confirmed individual override; flag the ordering if a conflicting explicit instruction is recovered.
- Keep source scope: given name, surname, full name, alias, title, honorific and nickname are distinct; do not expand surname-only or given-name-only mentions.
- Stable game DB identity is independent of localized names, paths, and filenames. Different characters with identical localized strings must remain distinct. Stable IDs not populated in this checkpoint.
- Apply approved names consistently across story, UI, profiles and textures. Do not globally replace English strings without checking the JP key and referent. Never change JP keys merely to standardize English.
- Resolve uncertain names with the maintainer. Unapproved names and candidate fixes remain pending.

## Real-world examples (policy-derived; not independent spelling ballots)

Kokoro Natsume, Kiruya Momochi, Yui Kusano, Hiyori Harusaki, Rei Shijō, Kyouka Hikawa, Kuuka Tomi, Akira Mosakuji, Ayane Hōjō, Akino Tōdō, Mifuyu Ōgami, Yuni Shinyōji, Kaya Kidō, Homare Tōno, Mana Senri, Hanako Kuroe, Neneka Utsushimi, Shifuna Agato. Verify original JP identity and spelling before editing; these examples are not a complete verified roster.

## Audit handoff

Initial source locations: src/BepInEx/Translation/en/Text/Character/1_Names.txt and Character/5_NamesStory.txt under that Text root. Prior candidate typos: Shefy / Sheffy, Vikara / Vikala, Violtet / Violet. These are audit leads, not additional maintainer-approved decisions. No whole-corpus counts, stable-ID verification or replacements in this slice.

Provenance: recorded from prior maintainer decisions in the project conversation. The original turn-by-turn approval transcript was not recovered in this session; explicit decisions are reconstructed from the available conversation record. No source code, translations, textures, workflows or migration changes. Volume II is documented separately. Keep this a living glossary; no automatic merge.
