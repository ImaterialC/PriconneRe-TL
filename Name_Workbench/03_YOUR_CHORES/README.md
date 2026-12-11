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
