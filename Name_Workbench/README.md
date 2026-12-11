# Name Texture Localization Workbench

This workbench is generated from the Japanese Name texture datamine, the current Global English assets, and the actual Kyouka-Reference SQLite metadata.

## Processing totals

- Japanese source IDs: 352
- Already translated IDs preserved: 126
- New direct copies and transparent-canvas copies generated and integrated: 111
- Recolors generated for visual review only: 37
- Genuine manual localization tasks: 78
- Unresolved IDs: 0
- Canonical character folders requiring manual work: 48

## Folder guide

- 01_AUTO_GENERATED: same-character, matching-style Global English copies. When the Japanese canvas is larger, the original English pixels are centered on an exact-size transparent canvas without resizing; accepted outputs are also integrated into the game's Crunchyroll character folders.
- 02_RECOLOR_REVIEW: deterministic palette transfers based on measured same-character Global Pink/Golden reference pairs. These are staging outputs only and were not integrated into the game directory.
- 03_YOUR_CHORES: only characters with no usable Global English template in either supported style. Original Japanese source textures are preserved here unchanged. See manual_replica_plan.csv to identify groups that can be covered by one manually translated master plus safe unit-ID replicas.
- 04_UNRESOLVED: metadata, source, dimension, or calibration failures. No unsupported mapping is fabricated.
- previews: contact sheets for quick visual review.

## Character identity handling

The metadata records costume variants such as Hiyori (New Year) and Pecorine (Summer), while the actual Name images display only the base character name. A trailing parenthetical qualifier is therefore collapsed for folder grouping; the per-unit starting rarity remains independent and determines the target palette.

## Manual variant replication

See manual_replica_plan.csv for per-character source-equivalence checks. Groups marked SAFE_AFTER_SINGLE_MASTER_TRANSLATION can be localized once at the listed master ID, then replicated to the remaining IDs while matching each Japanese canvas with transparent padding. No English lettering is fabricated for these groups; the first translated master must be supplied manually.

## Style mapping

- Starting rarity 1 or 2: Pink.
- Starting rarity 3: Golden.
- Other rarity values are not automatically assigned.

## Human review rule

Every file in 02_RECOLOR_REVIEW remains unapproved until visually checked. Structural checks do not prove perfect color/style fidelity. Do not treat these assets as production-ready until reviewed.

## Manual workload folders

- Crunchyroll/Aira/
- Crunchyroll/Akino & Saren/
- Crunchyroll/Ameth/
- Crunchyroll/Anemone/
- Crunchyroll/Anne & Grea/
- Crunchyroll/Arachne/
- Crunchyroll/Creditta/
- Crunchyroll/Croce/
- Crunchyroll/Echidna/
- Crunchyroll/Erika/
- Crunchyroll/Eris/
- Crunchyroll/Fio/
- Crunchyroll/Fubuki/
- Crunchyroll/Grace/
- Crunchyroll/Hatsune & Shiori/
- Crunchyroll/Ho-oh/
- Crunchyroll/Iroha/
- Crunchyroll/Kanon/
- Crunchyroll/Karin/
- Crunchyroll/Lind/
- Crunchyroll/Liza/
- Crunchyroll/Louise-Marie/
- Crunchyroll/Lyrael/
- Crunchyroll/Medusa/
- Crunchyroll/Miho/
- Crunchyroll/Misogi & Mimi & Kyoka/
- Crunchyroll/Misora/
- Crunchyroll/Naana/
- Crunchyroll/Nea/
- Crunchyroll/Nephi Nela/
- Crunchyroll/Precia/
- Crunchyroll/Qulia/
- Crunchyroll/Ranpha/
- Crunchyroll/Riri/
- Crunchyroll/Rurui/
- Crunchyroll/Sakura/
- Crunchyroll/Satsuki/
- Crunchyroll/Shinatsu/
- Crunchyroll/Shizuru & Rino/
- Crunchyroll/Sono/
- Crunchyroll/Tia/
- Crunchyroll/Vampy/
- Crunchyroll/Vikala/
- Crunchyroll/Violet/
- Crunchyroll/Wakana/
- Crunchyroll/Wurm/
- Crunchyroll/Yamato/
- Crunchyroll/Yukino/

## Source references

- Japanese textures: https://api.github.com/repos/ImaterialC/Misora-Reference/contents/Datamine/name?ref=main
- Global English textures: src/BepInEx/Translation/en/Other/Alpha/Name/
- Metadata database: https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/sample/master.db
