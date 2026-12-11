# Name Texture Localization Coverage Report

- Generated: `2026-12-11 13:41:07 UTC`
- Mode: `APPLY`
- Pillow available: `True`
- Total JP datamined textures scanned: **352**
- Recolor calibration pairs (official Crunchyroll Pink/Golden): **18**

## Triage Summary

| Bucket | Count | Action / Destination |
|---|---:|---|
| `EXISTING` | 121 | Preserved untouched in active EN Name tree |
| `EXACT_MATCH` | 88 | Byte-for-byte copy to `Generated/<Character>/` (88 written) |
| `NEEDS_RECOLOR` | 33 | Staged to `_work/name_localization/Needs_Review_Recolored/` (33 generated) |
| `MISSING_MASTER` | 85 | Grouped into `missing_masters.csv` (67 unique masters; 0 drafts rendered) |
| `SPECIAL_STYLE_REVIEW` | 25 | Logged in `special_style_review.csv` (dimension, palette, or metadata review) |

## Notes

- `New folder/` parity: **5** datamined IDs have files in `Name/New folder/`, which is excluded from release builds by `.github/workflows/release.yml` (`-xr!New folder`).
- Calibrated HSV centers: PINK=(334.2 deg, S=0.46, V=0.85); GOLDEN=(39.2 deg, S=0.63, V=0.74).

## unit_profile Cross-Check Mismatches

- Texture `1118` (unit `111801`): `unit_data` = `Pecorine (New Year)` / `ペコリーヌ（ニューイヤー）`; `unit_profile` = `ぺコリーヌ（ニューイヤー）` / `ぺコリーヌ（ニューイヤー）`
- Texture `1210` (unit `121001`): `unit_data` = `Pecorine (Overload)` / `ペコリーヌ（オーバーロード）`; `unit_profile` = `ぺコリーヌ（オーバーロード）` / `ぺコリーヌ（オーバーロード）`
- Texture `1804` (unit `180401`): `unit_data` = `Pecorine (Princess)` / `ペコリーヌ（プリンセス）`; `unit_profile` = `ぺコリーヌ（プリンセス）` / `ぺコリーヌ（プリンセス）`
- Texture `4271` (unit `427101`): `unit_data` = `ドクロ親父（サマー）` / `ドクロ親父（サマー）`; `unit_profile` = `ドクロ親父` / `ドクロ親父`

## Next Steps

1. Open `gallery.html` in a browser to review exact matches, staged recolors, and drafts side by side.
2. Run with `--apply` to write verified `EXACT_MATCH` files into `src/BepInEx/Translation/en/Other/Alpha/Name/Generated/`.
3. Inspect `_work/name_localization/Needs_Review_Recolored/` and remove any file you do not approve, then run `promote --apply` to move approved files into `Custom/` and fan them out to matching alts in `Generated/`.
4. Use `missing_masters.csv` to create one master PNG per missing character/style, then re-run `promote --apply` or `run --apply`.

## Offline Visual Review Artifacts

- Self-contained JP references: 352 PNG files in jp_ref/.
- Recolor comparisons: previews/recolor_review_sheet_001.png, previews/recolor_review_sheet_002.png, previews/recolor_review_sheet_003.png.
- Exact-match sample: previews/exact_match_sample_sheet.png.
- Special-style review: previews/special_style_review_sheet_001.png, previews/special_style_review_sheet_002.png.
