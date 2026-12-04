# Atlas Delta — PriconneRe-TL

Atlas Delta is an English-language companion utility for the existing AtlasTools workflow. It carries translated sprites from an older atlas into a newly dumped atlas while keeping the latest Unity sprite metadata. It does not replace or modify the legacy `AtlasTools.exe`.

## Why Atlas Delta?

A Unity atlas is a packed texture plus JSON metadata (`mSprites`). After a game update, sprite positions and packing order can change. Reusing an older atlas image with older coordinates can therefore produce broken or misplaced graphics.

Atlas Delta always starts with the **new raw atlas PNG**. It copies only explicitly selected translated sprite crops from the old translated atlas into their locations defined by the new metadata. Every other sprite—including newly inserted game assets—remains from the latest raw dump. The latest JSON metadata is copied to the output folder.

## Repository paths

The defaults follow this repository layout:

- Old translated atlases: `src/BepInEx/Translation/en/Other/atlases`
- New raw atlas dump: `src/BepInEx/Translation/en/Texture/Atlas`
- Output / plugin folder: `src/BepInEx/Translation/en/Other/atlases`
- Previous raw atlas dump: optional; use a backup of `Texture/Atlas` from before the game update when available

Each atlas needs a matching PNG/JSON pair. For example:

```text
Old translated folder:
  AtlasCommon [OLDHASH].png
  AtlasCommon.json

New raw dump folder:
  AtlasCommon [NEWHASH].png
  AtlasCommon.json
```

The PNG and JSON in each folder must belong to the same dump generation. Sprite rectangles are read using Unity coordinates, whose origin is at the bottom-left.

## Run on Windows

1. Install Python 3.10 or newer. The Windows Python Launcher (`py`) must be available.
2. Run `run_atlas_delta.bat`. The launcher installs the Pillow dependency if it is missing, extracts `AtlasDeltaSource.zip`, and starts the GUI.
3. Confirm the translated, new raw dump, optional previous raw dump, and output folders.
4. Click **Scan / Compare**. Atlases are matched by atlas name (the PNG hash suffix is ignored); sprites are matched by metadata name and duplicate occurrence, not by their packed coordinates.
5. Inspect `SOURCE CHANGED` and `UNCLASSIFIED DIFF` entries using the three-panel preview. Select only sprites that contain artwork you actually translated. Do not select every changed sprite.
6. `AUTO SAFE` entries are selected automatically from the manifest. Use **Select AUTO SAFE** to reset the selection to that safe set.
7. Click **Generate Selected**. The output PNG uses the new dump's filename/hash, and the JSON metadata is copied from the new dump.

## Sprite status

| Status | Meaning | Default action |
|---|---|---|
| `AUTO SAFE` | Previously selected as translated; the source pixel hash and dimensions still match the saved manifest or previous raw baseline | Selected |
| `SOURCE CHANGED` | A previously translated sprite's source pixels changed in the new game dump | Inspect; not selected |
| `UNCLASSIFIED DIFF` | The old translated crop differs from the new raw crop, but the tool cannot determine whether this is a translation or a game-side change | Inspect; not selected |
| `SIZE CHANGED` | The sprite width or height changed | Blocked; never copied or resized automatically |
| `UNCHANGED` | No visual difference was found | Not selected |
| `NEW SPRITE` | The sprite exists only in the latest metadata | Kept from the new raw atlas |

## First migration and future updates

For the most reliable first scan, provide a copy of the **previous raw atlas dump** as the optional baseline folder. The tool compares that baseline with the old translated atlas to identify which sprites were actually edited, then compares the baseline with the new dump to detect game-side source changes.

If no previous raw dump is available and no manifest exists yet, differences are marked `UNCLASSIFIED DIFF`. This is intentional: the tool cannot safely infer whether a changed crop is a translation or a new/updated game asset.

After generation, `.atlas_delta_manifest.json` records the selected sprite names, dimensions, and current raw-source pixel hashes. On the next update, unchanged source sprites can be marked `AUTO SAFE`. A changed source is marked `SOURCE CHANGED` for manual review. Entries awaiting review are retained in the manifest so the tool does not forget translations that have not yet been migrated.

## Safety behavior

- The latest raw dump folder is never used as the output folder.
- The new raw atlas is always the base image; unselected and new sprites remain untouched.
- Selected sprite crops replace destination pixels exactly, including transparent pixels.
- Sprites with changed dimensions are never resized or copied automatically.
- Unknown differences are never treated as translations automatically.
- Existing output PNG/JSON files are backed up under `_AtlasDeltaBackup/<timestamp>/` before replacement (enabled by default).
- Obsolete translated PNG hashes for the same atlas are retired only after the new PNG and metadata have been written successfully.
- The legacy `AtlasTools` files are not changed.

## Source, tests, and build

The English-language application source and unit tests are bundled in `AtlasDeltaSource.zip`. Extract it with 7-Zip, or run:

```powershell
py -3 -m zipfile -e AtlasDeltaSource.zip source
py -3 -m pip install -r requirements.txt
py -3 -m unittest -v source/test_atlas_delta.py
```

GitHub Actions runs the test suite on Windows and builds a standalone `AtlasDelta.exe` with PyInstaller. The executable is published as the `AtlasDelta-Windows` workflow artifact.

## Known limitations

- Sprite matching uses `(name, occurrence)` within `mSprites`. Duplicate names are retained in their metadata order; inspect duplicates carefully if the game changes their ordering.
- Each input folder must contain exactly one PNG per atlas name. Multiple PNGs with the same atlas base name are treated as ambiguous and stop the scan.
- New atlases with no translated predecessor are reported and left untouched.
- Atlas Delta processes PNG/JSON atlas pairs only. It does not dump game assets or modify Unity bundles.
