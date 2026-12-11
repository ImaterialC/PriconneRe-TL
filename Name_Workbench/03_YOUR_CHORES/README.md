# YOUR_CHORES — Manual Name Texture Localization

This folder contains **78 original Japanese Name textures grouped into 48 character folders**. These are the current localization tasks for which no usable Global English master exists in the matching style.

## What can be replicated after one translation

The source-equivalence audit found **7 safe multi-ID groups**. For these groups, the Japanese source PNGs are pixel-identical at the same canvas size and all target IDs use the same Pink/Golden style. Translate the master once; the remaining ID can be generated with transparent canvas padding if needed.

| Character | Translate this master ID | Replica ID |
|---|---:|---:|
| Fubuki | 1302 | 1401 |
| Grace | 1330 | 1389 |
| Louise-Marie | 1323 | 1399 |
| Nephi Nela | 1297 | 1382 |
| Violet | 1331 | 1380 |
| Wakana | 1301 | 1387 |
| Wurm | 1278 | 1405 |

This removes **7 duplicate texture-output tasks** from the manual workload once the master translations exist. It does not create English lettering automatically.

## Groups that need source review first

Fourteen other multi-ID groups were not marked safe because their Japanese images are not pixel-identical after centered transparent padding or use different canvas dimensions/layouts. Compare their source PNGs before deciding whether a single English master can be reused:

`Ameth, Anemone, Creditta, Croce, Eris, Karin, Lyrael, Misora, Nea, Precia, Qulia, Ranpha, Riri, Vampy`

The remaining 27 character groups contain one texture ID each.

The complete ID list, source dimensions, master IDs, and replication decisions are in [`../manual_replica_plan.csv`](../manual_replica_plan.csv).

## How to create replicas for a cleared group

1. Translate the listed master Japanese texture.
2. Save the translated master PNG under:

   `Name_Workbench/manual_masters/Crunchyroll/<CharacterName>/chara_name_<MASTER_ID>.png`

3. Preview the operation:

   ```bash
   python tools/name_localization/replicate_manual_variants.py --character "Fubuki" --dry-run
   ```

4. When the dry run lists the expected IDs and sizes, generate the replicas:

   ```bash
   python tools/name_localization/replicate_manual_variants.py --character "Fubuki"
   ```

Generated replicas are staged in `Name_Workbench/05_MANUAL_REPLICAS/Crunchyroll/<CharacterName>/` and written to the game's corresponding `Crunchyroll/<CharacterName>/` folder. The script preserves the English master pixels, only adds transparent padding to a larger Japanese canvas, refuses unsafe groups and style mismatches, and refuses to overwrite a different existing file. The master PNG itself is the manually translated input and must also be integrated into the game folder.

Do not run the command for a character unless its row in `manual_replica_plan.csv` says `SAFE_AFTER_SINGLE_MASTER_TRANSLATION`.


## Source-equivalence audit (2026-12-11)

A follow-up byte-level audit checked all 78 PNGs in this folder. The set contains **64 unique Git blobs** and **14 exact duplicate pairs**. The duplicate pairs are recorded in [`../manual_source_equivalence.csv`](../manual_source_equivalence.csv); the 64 unique candidate master artworks are listed in [`../manual_master_inventory.csv`](../manual_master_inventory.csv).

Seven duplicate pairs are the previously approved whole-character groups supported by the current replica helper. Seven additional exact duplicate pairs occur inside character groups that are still marked `REVIEW_BEFORE_REPLICATING`. Those seven pairs are safe at the source-file level, but the current helper rejects the entire mixed group; do not use it for those pairs until subgroup-aware checks are implemented. The inventory is a work queue, not an approval of any English artwork. Name/VA transcription, Latin spelling verification, and visual asset creation remain pending for every master.


## Character-name localization review

Before generating final English masters, review [`manual_character_name_audit.csv`](../manual_character_name_audit.csv). It records source-Japanese spellings and possible English-name discrepancies. In particular, the official Nippon Columbia audio title maps `リリ` to **Lily** and `クリア` to **Clear**; other entries are marked provisional. No folder or manifest name has been changed automatically. Do not render final artwork for flagged names until their canonical English spelling is settled.


## Exact duplicate subgroups

Seven byte-identical pairs were found inside character groups that the original character-level helper marks for review. These pairs are listed with their source hashes in `../manual_source_equivalence.csv`. They must be handled with the subgroup helper, not with the original `--character` mode.

After the translated master has been created at `Name_Workbench/manual_masters/Crunchyroll/<CharacterName>/chara_name_<MASTER_ID>.png`, preview one pair first:

```powershell
python tools/name_localization/replicate_manual_exact_pair.py --master-id 1317 --replica-id 1408 --dry-run
```

Stage the exact translated master bytes under `05_MANUAL_REPLICAS` (does not touch the game folder):

```powershell
python tools/name_localization/replicate_manual_exact_pair.py --master-id 1317 --replica-id 1408
```

Only after visual approval, explicitly integrate the replica into the game folder:

```powershell
python tools/name_localization/replicate_manual_exact_pair.py --master-id 1317 --replica-id 1408 --integrate
```

The subgroup helper verifies the registered pair, manifest SHA-256 values, Git blob identity, source dimensions, target style/rarity, and master canvas size. It refuses conflicting destination files. Its CI coverage currently uses synthetic PNG fixtures; it has not yet been exercised with a real translated master.


## Japanese-to-English text transcription

The 64 unique source artwork rows now have candidate Japanese text and VA transcriptions in [`manual_text_transcription.csv`](../manual_text_transcription.csv). These are preparation data only: English character spellings flagged in [`manual_character_name_audit.csv`](../manual_character_name_audit.csv) and all VA romanizations still require final verification before any master PNG is rendered. The inventory status now reflects that source text transcription is done, romanization review remains pending, and no English artwork has been rendered.
