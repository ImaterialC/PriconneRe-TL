# Name Texture Validation Report

## Summary

| Work status | IDs |
|---|---:|
| EXISTING | 126 |
| AUTO_GENERATED | 84 |
| RECOLOR_REVIEW | 33 |
| MANUAL_REQUIRED | 78 |
| UNRESOLVED | 31 |
| TOTAL | 352 |

## Automated checks

| Check | Result |
|---|---:|
| Source PNG IDs inventoried | 352 |
| Unique manifest IDs | 352 |
| Metadata mappings accepted | 352 |
| Direct-copy outputs with identical SHA-256 | 84 |
| Direct-copy dimension checks passed | 84 |
| Recolor dimension checks passed | 33 |
| Recolor alpha-preservation checks passed | 33 |
| Manual source copies preserved byte-identically | 78 |
| Existing files overwritten | 0 |

## Recolor calibration

- Usable same-character Pink/Golden pairs: 18
- Pink-to-Golden training samples: 93,279
- Golden-to-Pink training samples: 94,407

| Character | Pink reference ID | Golden reference ID | Dimensions | Alpha mask IoU |
|---|---:|---:|---|---:|
| Aoi | 1040 | 1107 | 256x128 | 0.9868 |
| Ayane | 1023 | 1086 | 256x128 | 0.9996 |
| Chika | 1042 | 1084 | 256x128 | 0.9801 |
| Hiyori | 1001 | 1087 | 256x128 | 0.9475 |
| Io | 1101 | 1018 | 256x128 | 1.0000 |
| Kokkoro | 1059 | 1119 | 256x128 | 1.0000 |
| Kuuka | 1045 | 1095 | 256x128 | 0.9762 |
| Kyaru | 1060 | 1078 | 256x128 | 0.9671 |
| Mimi | 1020 | 1113 | 256x128 | 0.9726 |
| Misaki | 1050 | 1083 | 256x128 | 0.9995 |
| Nozomi | 1116 | 1029 | 256x128 | 0.9492 |
| Pecorine | 1058 | 1075 | 512x128 | 1.0000 |
| Rin | 1026 | 1127 | 256x128 | 0.9707 |
| Shinobu | 1031 | 1081 | 256x128 | 1.0000 |
| Suzume | 1025 | 1077 | 256x128 | 1.0000 |
| Suzuna | 1016 | 1100 | 256x128 | 0.9581 |
| Tamaki | 1046 | 1079 | 256x128 | 0.9531 |
| Yui | 1002 | 1088 | 256x128 | 0.9993 |

All recolors preserve the source alpha channel and dimensions. They are deliberately not integrated into the production translation folder. The palette classifier is heuristic; visual review is still required.

## Profile cross-reference differences

- Texture 1118 / unit 111801: unit_data ペコリーヌ（ニューイヤー） vs unit_profile ぺコリーヌ（ニューイヤー）.
- Texture 1210 / unit 121001: unit_data ペコリーヌ（オーバーロード） vs unit_profile ぺコリーヌ（オーバーロード）.
- Texture 1804 / unit 180401: unit_data ペコリーヌ（プリンセス） vs unit_profile ぺコリーヌ（プリンセス）.

## Failed or uncertain checks

No structural recolor failures or uncertain palette-classifier outcomes.
- Unit 1212 (Labyrista): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1295 (Chieru): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1318 (Homare): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1321 (Rem): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1322 (Nozomi): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1329 (Io): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1335 (Saren): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1337 (Labyrista): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1344 (Chika): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1346 (Aoi): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1348 (Tsumugi): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1351 (Sheffy): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1357 (Hiyori): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1364 (Yui): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1365 (Shizuru): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1371 (Ninon): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1374 (Kasumi): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1376 (Kokkoro): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1379 (Rino): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1388 (Shiori): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1390 (Kyouka): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1391 (Kyaru): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1393 (Maho): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1398 (Sheffy): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1407 (Saren): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1801 (Hiyori): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1802 (Yui): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1803 (Rei): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1805 (Kokkoro): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1806 (Kyaru): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).
- Unit 1812 (Sheffy): DIMENSION_MISMATCH — English reference dimensions (256, 128) differ from Japanese source (512, 128).

## Preserved existing assets outside the datamine list

The following English unit IDs were found in the target Name tree but not in the 352 Japanese source list: 1309, 1419. They were not moved or modified.

## Manual localization folders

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

## Preview sheets

- Auto-generated: 7 sheet(s)
- Recolor review: 3 sheet(s)
- Manual chores: 7 sheet(s)

## Scope and limitations

- Metadata names were read from the actual unit_data table after schema inspection; unit_id // 100 was tested against every Japanese filename.
- Parenthetical costume/variant qualifiers were collapsed to canonical character folder names because the Japanese and English texture pairs visibly render only the base character label.
- Rarity is taken from the matched unit_data row, not inferred from image color.
- Existing Global English assets were left in place, including root and New folder assets.
- Recolor candidates need human visual acceptance; a classifier pass alone is not a quality approval.
- No unresolved mapping is guessed or silently omitted.
