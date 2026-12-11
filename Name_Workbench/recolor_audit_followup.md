# Recolor Quality Audit — Follow-up

**Audit date:** 2026-12-11  
**Branch:** `feat/complete-name-texture-localization`  
**Audited HEAD:** `70e34203af7fe418dfb51c6e91c5380d94a89384`  
**Scope:** all 37 recolor review entries, distinct review PNGs, representative official Global Pink/Golden references, and the recolor implementation.

## Executive result

- All **37** manifest entries remain `NEEDS_VISUAL_REVIEW`; none is approved for integration.
- The 37 entries correspond to **31 distinct PNG blobs**. Six pairs are byte-identical:
  - Akari: 1137 / 1240
  - Eriko: 1170 / 1299
  - Nanaka: 1133 / 1237
  - Rei: 1140 / 1225
  - Yukari: 1222 / 1268
  - Yuki: 1176 / 1263
- A visual comparison was made against six existing official Global Pink textures (Hiyori 1001, Yui 1002, Rei 1003, Misogi 1004, Matsuri 1005, Akari 1006) and six official Global Golden textures (Anna 1009, Maho 1010, Rino 1011, Hatsune 1012, Kasumi 1014, Io 1018).
- The current recolors generally reach the intended broad palette, but visual similarity to official Global treatment is inconsistent. They remain staging-only.

## Visual findings

### Pink targets

The official Global Pink examples use a relatively bright rose-pink fill, pale/high-key highlights, clear rose midtones, and a distinct darker pink/mauve bevel or outline. Several reviewed candidates retain a darker or more magenta/mauve appearance in important outline and shadow regions. The result can read as “pink” while still differing from the official Pink material treatment.

A key comparison already documented in the handoff is Akino 1267 against official Akari 1006. The generated Akino candidate is visibly darker and more mauve than the official Pink reference. Other candidates were reviewed in the complete 31-image set; the same issue is not identical in every file, so approval must remain per asset.

### Golden targets

The official Global Golden examples use bright champagne-like highlights, saturated warm-gold/amber midtones, and deeper orange-brown bevel/shadow separation. Several reviewed candidates lean pale cream/yellow and do not reproduce the same amber depth and highlight-to-shadow contrast.

The documented Akari 1137 versus official Akino 1032 comparison is representative: the candidate is recognizably Golden but appears paler and less amber-rich than the official reference. Other files vary, and should not be blanket-rejected or approved based solely on this example.

### Background and material regions

The style is not limited to the large character-name glyphs. Banner/accent colors, bevel edges, the smaller VA line, and low-alpha anti-aliased boundaries all contribute to the final style. A palette classifier cannot establish that every such region has been converted correctly.

## Implementation diagnosis

Relevant implementation: `tools/name_localization/process_assets.py`.

1. `train_recolor_models()` samples corresponding pixels from same-character Pink/Golden pairs, after selecting pairs with alpha-mask IoU >= 0.92.
2. Training bins are keyed only by source HSV hue and saturation (72 hue bins x 20 saturation bins).
3. The trainer calculates target hue and target saturation means. The target HSV Value is read but not incorporated into the learned model.
4. `recolor()` applies the learned target hue/saturation, but explicitly reuses the **source** HSV Value for each output pixel.
5. The completed lookup grid uses nearest occupied bins; it does not interpolate between neighboring bins.

Consequently, the current model cannot learn the target style's luminance/highlight/shadow distribution. This explains why a candidate can receive the correct broad palette classification yet retain source-specific tonal character. The current model also has no explicit semantic separation for glyph fill, highlight, bevel/outline, VA lettering, and banner accents.

## Recommended benchmark before any regeneration

Do not replace the 37 outputs in bulk. Build a small, reproducible benchmark with:

1. A baseline run using the current model.
2. A luminance-aware transfer model (e.g. a 3D HSV mapping or CIELAB mapping that learns target L*/Value as well as chroma).
3. A region-aware candidate that distinguishes major glyph material, outline/bevel, VA text, and banner/accent regions while preserving the source alpha and geometry.

Use leave-one-character-pair-out validation across the 18 calibration pairs. For each held-out character, train on the other pairs, transform one style into the other, and compare with the official held-out counterpart. Report at least median and 90th-percentile Delta E (preferably CIEDE2000), luminance percentile/contrast differences, alpha identity, dimensions, and a side-by-side contact sheet. This avoids reporting training-pair fit as evidence of generalization.

Acceptance gates:
- Source canvas dimensions and alpha channel remain exact.
- No glyph geometry or decorative geometry is moved, stretched, or resampled.
- Target luminance and palette behavior improve against held-out official references.
- No prominent opposite-style accent remains.
- Human visual review passes every output individually.

If the benchmark does not demonstrate a repeatable improvement, keep the affected assets in review and mark them for manual recreation. Do not integrate them.

## Localized-master generation experiment

A first image-generation concept test was attempted for Fubuki 1302 (`フブキ`; `CV: 花井美春`; intended English text `Fubuki` / `VA: Miharu Hanai`). It was **rejected as a production asset**: its generated canvas was 2172x724 (3:1), whereas the source is 512x128 (4:1); it changed the typography and VA-line treatment, and did not preserve the original pixel geometry. The generated concept was not committed to the repository and must not be used as a translated master.

This experiment shows that unconstrained text-to-image recreation is not yet an acceptable substitute for source-aware text replacement. A viable master-creation method must retain exact source canvas dimensions, transparency, background and decorative pixels, and accurately render every name/VA string.

## Safety and repository state

- No file in the production game Name directory was changed.
- No JP source texture was moved or deleted.
- No recolor was integrated or approved.
- No existing translated asset was overwritten.
- PR #63 remains open and unmerged.
