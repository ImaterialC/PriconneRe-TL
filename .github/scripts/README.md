# PriconneRe-TL Automation and Validation Scripts

This directory contains the PowerShell scripts and data files for GitHub Release notes and Discord notifications, plus the standard-library XUnity translation validator used by the separate read-only translation CI workflow.

## File Manifest

- `initialize.ps1` — Sets UTF-8 console encoding and provides safe `.psd1` loaders, watchlist parsers, and UTF-16 surrogate-safe truncation utilities.
- `make_changelog.ps1` — Parses `git diff --name-status -M` against the previous release tag, separates **Added**, **Updated**, **Renamed**, **Moved**, and **Deleted** items, renders dynamic Summary table columns, inspects watched `.ini` / `.cfg` keys, and writes `RELEASE_NOTE` plus `CHANGES.json`.
- `make_announce.ps1` — Builds Kokkoro's deterministic seasonal/calendar/birthday greeting (`<= 380` UTF-16 chars) and the compact Discord announcement (`<= 2000` UTF-16 chars total including role mention).
- `convert_png8.ps1` — Converts 32-bit PNG translation textures in-place to 8-bit indexed PNG with full `tRNS` alpha transparency using `pngquant` during compressed release packaging.
- `test_pngquant_local.ps1` — Non-destructive local benchmark and sample generator for testing `pngquant` output across XUAT, AlphaSwap, and PriconneTLFixup texture folders.
- `validate_xunity.py` — Read-only, baseline-aware UTF-8, RHS delimiter-hygiene, and stateless glossary placeholder-leak (`[[G_...` / `G_<TAG>_<ID>`) checks for changed XUnity `.txt` files. Uses only the Python standard library.
- `test_validate_xunity.py` — Standard-library regression tests for the XUnity validator.
- `kokkoro_greetings.psd1` — Editable dialogue pools for Kokkoro's birthday (May 11, H-6 to H+1), Gourmet Guild birthdays (H-1 to H), seasonal/calendar holidays (H-3 to H+1), and context/seasonal lines.
- `character_birthdays.psd1` — Official Japanese birthday list for 105+ *Princess Connect! Re:Dive* characters appended politely on exact birthdays.
- `changelog_blacklist.txt` — Regex patterns excluded from release changelogs (auto-generated translation dumps, backups, archives, `.psd` files).
- `config_watchlist.txt` — Sections and keys in `BepInEx/config/` that trigger a critical configuration warning banner when modified.
- `plugin_map.psd1` & `story_prefix.psd1` — Optional friendly display label mappings for plugins and story folders.
- `test_changelog.ps1` — Local acceptance and regression test suite (`pwsh -ExecutionPolicy Bypass -File .\.github\scripts\test_changelog.ps1`).

## Translation Pull-Request Validation

The separate `.github/workflows/translation-validation.yml` workflow runs on pull requests targeting `master` (or `ci/translation-pr-validation` during infrastructure integration) when XUnity English text `.txt` files, the validator, its regression tests, or the workflow change. It declares `contents: read`, references no secrets, does not invoke the release workflow, and disables checkout credential persistence. PR-head regression tests execute on a separate ephemeral runner; the translation gate runs only base-revision validator code against candidate Git blobs. Only the data checkout needs full history. During initial installation, a missing trusted validator is allowed only for PRs with no translation text changes; otherwise validation fails closed. Review workflow changes before integration because a PR can propose changes to its own workflow definition.

The validator checks only changed files under `src/BepInEx/Translation/en/Text/`. It compares candidate findings with the merge-base version of each file so existing encoding or delimiter findings do not block unrelated edits. UTF-8 fingerprints identify raw-line context, byte offset, and occurrence; RHS findings identify the mapping key, its occurrence ordinal (including clean duplicates), and delimiter suffix. Identical/reordered duplicate records have no intrinsic stable identity, so changing duplicate order or editing a malformed raw line may require correction rather than grandfathering. Added files use an empty baseline; unexpected blob-read errors exit with status 2. It does not rewrite translation files.

### Manual validation of existing PR #83

GitHub only makes `workflow_dispatch` available after the workflow exists on the default branch. After this workflow is merged to `master`, run it from the `master` branch. The defaults are already pinned to PR #83's authorized base and head. The equivalent CLI command is:

```sh
gh workflow run translation-validation.yml \
  --repo ImaterialC/PriconneRe-TL \
  --ref master \
  -f base_ref=9cfbb58886d76bad4371db5791b44ee0f202b1ba \
  -f head_ref=a4c53b35ec142cc2158e970da1415c32348530da
```

This validates the pinned PR #83 commit as data; it does not push to, amend, or otherwise modify that PR. For a local run, first fetch both commits, then execute:

```sh
python .github/scripts/test_validate_xunity.py
python .github/scripts/validate_xunity.py --repo-dir . --base-ref 9cfbb58886d76bad4371db5791b44ee0f202b1ba --head-ref a4c53b35ec142cc2158e970da1415c32348530da
```
