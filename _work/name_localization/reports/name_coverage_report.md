# Name Texture Localization Coverage Report

- Generated: `2026-12-11 20:34:07 UTC`
- Mode: `APPLY`
- Pillow available: `True`
- Total JP datamined textures scanned: **352**
- Recolor 2D `(V, S)` LUT (`20x16`): **18/18** pixel-aligned Crunchyroll pairs (populated bins: P->G `110`, G->P `203`)
- Canvas padding (`256x128 -> 512x128` at `(128, 0)`): **30** total (26 same-style in `Generated/`, 4 recolored in `Needs_Review_Recolored/`)
- Draft renderer: **78** rendered into `reports/Draft_Rendered/` (excluded IDs: `1185`; font: `DejaVuSansCondensed-Bold.ttf`)

## Triage Summary

| Bucket | Count | Action / Destination |
|---|---:|---|
| `EXISTING` | 121 | Preserved untouched in active EN Name tree |
| `EXACT_MATCH` | 115 | Byte-for-byte copy or transparent pad to `Generated/<Character>/` (115 written; 26 padded) |
| `NEEDS_RECOLOR` | 37 | 2D LUT recolor to `_work/name_localization/Needs_Review_Recolored/` (37 generated; 4 padded) |
| `MISSING_MASTER` | 79 | Copied to `reports/Missing_Masters/` (79) & grouped in `missing_masters.csv` (61 unique masters; 78 drafts rendered) |
| `SPECIAL_STYLE_REVIEW` | 0 | Logged in `special_style_review.csv` (dimension, palette, or metadata review) |

## Notes

- `New folder/` parity: **5** datamined IDs have files in `Name/New folder/`, which is excluded from release builds by `.github/workflows/release.yml` (`-xr!New folder`).
- Calibrated HSV centers: PINK=(334.2 deg, S=0.47, V=0.86); GOLDEN=(39.4 deg, S=0.63, V=0.75).

## unit_profile Cross-Check Mismatches

- Texture `1118` (unit `111801`): `unit_data` = `Pecorine (New Year)` / `ペコリーヌ（ニューイヤー）`; `unit_profile` = `ぺコリーヌ（ニューイヤー）` / `ぺコリーヌ（ニューイヤー）`
- Texture `1210` (unit `121001`): `unit_data` = `Pecorine (Overload)` / `ペコリーヌ（オーバーロード）`; `unit_profile` = `ぺコリーヌ（オーバーロード）` / `ぺコリーヌ（オーバーロード）`
- Texture `1804` (unit `180401`): `unit_data` = `Pecorine (Princess)` / `ペコリーヌ（プリンセス）`; `unit_profile` = `ぺコリーヌ（プリンセス）` / `ぺコリーヌ（プリンセス）`
- Texture `4271` (unit `427101`): `unit_data` = `ドクロ親父（サマー）` / `ドクロ親父（サマー）`; `unit_profile` = `ドクロ親父` / `ドクロ親父`

## Next Steps

1. Open `gallery.html` or the PNG contact sheets in `reports/previews/` to review exact matches, padded canvases, 2D-LUT recolors, and two-line rendered drafts.
2. Run with `--apply` to write verified `EXACT_MATCH` files into `src/BepInEx/Translation/en/Other/Alpha/Name/Generated/`.
3. Inspect `_work/name_localization/Needs_Review_Recolored/` and `reports/Draft_Rendered/`, remove any rejected files, then run `promote --apply` to move approved files into `Custom/` and fan them out to matching alts in `Generated/`.
4. Use `reports/Missing_Masters/` and `missing_masters.csv` to craft hand-made masters for remaining missing characters.

## Offline Visual Review Artifacts

- Self-contained JP references: 352 PNG files in `jp_ref/`.
- Recolor comparisons: `previews/recolor_review_sheet_001.png`, `previews/recolor_review_sheet_002.png`, `previews/recolor_review_sheet_003.png`, `previews/recolor_review_sheet_004.png`.
- Padded canvas review: `previews/padded_canvas_review_sheet_001.png`, `previews/padded_canvas_review_sheet_002.png`, `previews/padded_canvas_review_sheet_003.png`.
- Draft rendered review: `previews/draft_rendered_sheet_001.png`, `previews/draft_rendered_sheet_002.png`, `previews/draft_rendered_sheet_003.png`, `previews/draft_rendered_sheet_004.png`, `previews/draft_rendered_sheet_005.png`.
- Exact-match sample: `previews/exact_match_sample_sheet.png`.
- Special-style review: `previews/special_style_review_sheet_001.png`.
