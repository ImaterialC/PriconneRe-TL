# Fubuki Manual Master Pilot — Preflight Record

**Audit date:** 2026-12-11  
**Branch:** `feat/complete-name-texture-localization`  
**Status:** `PREFLIGHT_VERIFIED` / `ARTWORK_NOT_RENDERED`

## 1. Source identity

| Field | Verified value |
|---|---|
| Character | Fubuki |
| Master texture ID | 1302 |
| Exact duplicate | 1401 |
| Japanese display name | フブキ |
| Japanese voice actor credit | 花井美春 |
| Target English name | Fubuki |
| Target English voice actor credit | Miharu Hanai |
| Target style | GOLDEN |
| Source canvas | 512 × 128 |
| Source path | `Name_Workbench/03_YOUR_CHORES/Crunchyroll/Fubuki/chara_name_1302.png` |
| Source SHA-256 | `61a64b572443c89fc95cf9238638f9acb9a09b7c0e42af834da1f17498fca615` |
| Source Git blob | `3c5d86d629b5282d527612a711235a6d98fb9e61` |

The source-equivalence register identifies IDs 1302 and 1401 as an exact duplicate pair. The translated master must still pass visual approval before the replica is staged.

## 2. Text verification

The transcription row is now updated from candidate status:

- **Name:** The official Cygames character page uses the English display name **Fubuki** and identifies the Japanese voice credit as 花井美春.
- **Voice actor credit:** The official Cygames YouTube channel's video description for *Buzz Tune*, published 2026-08-26, explicitly lists **Fubuki (CV: Miharu Hanai)**.

Sources:
- Cygames official character profile: https://priconne-redive.jp/character/fubuki/
- Cygames official channel, *[Princess Connect! Re: Dive] Buzz Tune [July 2026 Event ED]* (2026-08-26): https://www.youtube.com/watch?v=6OuRbdORhCE

The intended rendered strings are therefore:

```text
Fubuki
VA: Miharu Hanai
```

## 3. Visual preflight

The 512 × 128 Japanese source has two text-bearing regions:

1. The Japanese character name sits over a dark grey decorative banner in the upper region. The gold lettering, outlines, and banner overlap spatially.
2. The `CV: 花井美春` credit occupies the lower region.

Existing Global Golden assets in the same production directory provide visual references, including:

- `src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Anna/chara_name_1009.png`
- `src/BepInEx/Translation/en/Other/Alpha/Name/Crunchyroll/Hatsune/chara_name_1012.png`

These are references for the established Golden finish, not layout templates to copy blindly. Fubuki's 512 × 128 canvas and banner composition must remain intact.

## 4. Production constraints

The pilot must satisfy all of the following:

- Keep the output canvas exactly 512 × 128.
- Preserve the original RGBA mode and intended transparency.
- Do not scale, stretch, or globally resample the source.
- Preserve the banner silhouette and every non-text decorative pixel wherever possible.
- Remove only the Japanese glyphs and their associated text effects; a rectangular erase over the banner is not acceptable.
- Render the verified English name and VA credit with a Golden treatment consistent with the accepted Global references.
- Inspect the full-resolution output and compare it side-by-side with the Japanese source and official Golden references.
- Keep the output in `Name_Workbench/manual_masters/Crunchyroll/Fubuki/chara_name_1302.png` until it is visually accepted.

## 5. Method decision and remaining validation

A source-aware renderer is required. The next implementation experiment should use explicit, reviewable glyph masks and a background-reconstruction method tested against the banner underneath the original lettering. The text layer should be rendered separately with controllable font, gradient, outline, highlight, and shadow parameters, then composited onto the preserved source canvas.

## 5.1 Renderer prototype added

A first source-preserving renderer prototype is now available at
`tools/name_localization/manual_master_renderer.py`.

The renderer:
- Requires an explicit grayscale glyph-removal mask; it will not erase a broad rectangular title area.
- Rejects mask/source dimension mismatches and refuses masks that touch the outer canvas edge or contain oversized scanline spans.
- Reconstructs masked scanline spans by interpolating between unmasked pixels immediately to the left and right. This is deliberately conservative and is only appropriate where the concealed background is locally smooth/continuous.
- Renders separately configurable English text layers with explicit font, bounding box, vertical gradient, stroke, and shadow.
- Refuses to resize the source or silently shrink text that does not fit its assigned box.
- Supports dry-run and refuses to overwrite an existing output unless `--force` is explicit.
- Reports outputs as `RENDERED_UNREVIEWED`; rendering is not visual approval.

Synthetic test coverage is in `tests/test_manual_master_renderer.py`. Five tests pass for flat-background reconstruction, mask boundary/dimension rejection, text-layer canvas preservation, dry-run behavior, output generation, and overwrite protection. These tests do not use the real Fubuki texture.

**Critical limitation:** horizontal interpolation is not a general inpainting method. It may fail around the Fubuki banner's edges, diagonal shapes, texture/stripes, or glyphs that overlap several background regions. The actual Fubuki erase mask, font files, text positions, and reconstructed source must be reviewed at full resolution before this renderer can be considered suitable for the pilot. No Fubuki output has been generated by this prototype.

The CI workflow now includes the renderer module in compile checks and runs its synthetic tests with the existing replica suite.

Do not use a whole-image text-to-image generation result as the production master. Do not remove all pixels in a broad rectangular title box: that would also erase the decorative banner.

**The mask-generation and reconstruction method has not yet been validated on this real Fubuki source.** No font/position recipe is approved yet.

## 6. Current completion state

- [x] Source ID, hash, dimensions, style, and duplicate relationship checked.
- [x] Character display name checked against the official Cygames page.
- [x] English voice actor spelling checked against the official Cygames channel credit.
- [x] Candidate text register updated.
- [ ] Japanese glyph masks prepared and reviewed.
- [ ] Background reconstruction validated on the real source.
- [ ] English text typography and placement approved.
- [ ] Master PNG rendered and visually accepted.
- [ ] Replica ID 1401 dry-run and staging completed.
- [ ] Any production integration explicitly approved.

No production texture was written or overwritten during this preflight.
